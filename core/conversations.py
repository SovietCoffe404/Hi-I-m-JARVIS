"""Conversaciones, archivos adjuntos y datos recordados. Todo en jarvis_memory.db."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from core.app_paths import get_data_dir

DB_PATH = os.path.join(get_data_dir(), "jarvis_memory.db")
NEW_TITLE = "Nueva conversación"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def make_title(text: str) -> str:
    line = " ".join((text or "").split())
    if not line:
        return NEW_TITLE
    first = next((i for i, ch in enumerate(line) if ch.isalnum()), 0)
    line = line[:first] + line[first].upper() + line[first + 1:]
    return line if len(line) <= 46 else line[:45].rsplit(" ", 1)[0] + "…"


class ConversationStore:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, created TEXT, updated TEXT,
                    pinned INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0,
                    summary TEXT DEFAULT '', summary_upto INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, role TEXT, content TEXT,
                    created TEXT, meta TEXT DEFAULT '{}');
                CREATE TABLE IF NOT EXISTS attachments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, kind TEXT, filename TEXT,
                    data TEXT, created TEXT, hidden INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created TEXT);
                CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id);
                CREATE INDEX IF NOT EXISTS idx_attachments_chat ON attachments(chat_id);
            """)
            self._migrate_v1(db)
        self.purge_deleted()

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.db_path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def _migrate_v1(self, db):
        """La versión 1.0 tenía una sola conversación: se conserva como un chat más."""
        if db.execute("PRAGMA user_version").fetchone()[0] >= 2:
            return
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation'").fetchone():
            columns = {r[1] for r in db.execute("PRAGMA table_info(conversation)")}
            notes_col = "notes" if "notes" in columns else "NULL"
            rows = db.execute(f"SELECT role, content, timestamp, {notes_col} AS notes FROM conversation ORDER BY id").fetchall()
            if rows:
                last = rows[-1]["timestamp"] or _now()
                chat_id = db.execute("INSERT INTO chats (title, created, updated) VALUES (?,?,?)",
                                     ("Conversación de JARVIS 1.0", rows[0]["timestamp"] or last, last)).lastrowid
                for r in rows:
                    meta = {"notes": json.loads(r["notes"])} if r["notes"] else {}
                    db.execute("INSERT INTO messages (chat_id, role, content, created, meta) VALUES (?,?,?,?,?)",
                               (chat_id, r["role"], r["content"], r["timestamp"], json.dumps(meta, ensure_ascii=False)))
        db.execute("PRAGMA user_version = 2")

    # ---------- chats ----------
    def create_chat(self, title: str = NEW_TITLE) -> int:
        with self._db() as db:
            return db.execute("INSERT INTO chats (title, created, updated) VALUES (?,?,?)",
                              (title, _now(), _now())).lastrowid

    def list_chats(self, query: str = "") -> list:
        sql = "SELECT * FROM chats c WHERE deleted=0"
        args = []
        if query.strip():
            like = "%" + query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            sql += (" AND (title LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM messages m WHERE m.chat_id=c.id "
                    "AND m.content LIKE ? ESCAPE '\\'))")
            args = [like, like]
        with self._db() as db:
            return [dict(r) for r in db.execute(sql + " ORDER BY pinned DESC, updated DESC, id DESC", args)]

    def get_chat(self, chat_id: int):
        with self._db() as db:
            row = db.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
        return dict(row) if row else None

    def _set(self, chat_id, **fields):
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._db() as db:
            db.execute(f"UPDATE chats SET {cols} WHERE id=?", (*fields.values(), chat_id))

    def rename_chat(self, chat_id, title):
        self._set(chat_id, title=(title or "").strip()[:80] or NEW_TITLE)

    def pin_chat(self, chat_id, pinned: bool):
        self._set(chat_id, pinned=int(pinned))

    def delete_chat(self, chat_id):
        """Se puede deshacer hasta cerrar JARVIS; al volver a abrir se borra de verdad."""
        self._set(chat_id, deleted=1)

    def restore_chat(self, chat_id):
        self._set(chat_id, deleted=0)

    def purge_deleted(self):
        with self._db() as db:
            for table in ("messages", "attachments"):
                db.execute(f"DELETE FROM {table} WHERE chat_id IN (SELECT id FROM chats WHERE deleted=1)")
            db.execute("DELETE FROM chats WHERE deleted=1")

    def set_summary(self, chat_id, summary, upto):
        self._set(chat_id, summary=summary, summary_upto=upto)

    # ---------- mensajes ----------
    def add_message(self, chat_id, role, content, meta=None) -> int:
        with self._db() as db:
            mid = db.execute("INSERT INTO messages (chat_id, role, content, created, meta) VALUES (?,?,?,?,?)",
                             (chat_id, role, content, _now(), json.dumps(meta or {}, ensure_ascii=False))).lastrowid
            db.execute("UPDATE chats SET updated=? WHERE id=?", (_now(), chat_id))
        return mid

    def messages(self, chat_id) -> list:
        with self._db() as db:
            rows = db.execute("SELECT * FROM messages WHERE chat_id=? ORDER BY id", (chat_id,)).fetchall()
        return [{**dict(r), "meta": json.loads(r["meta"] or "{}")} for r in rows]

    def delete_from(self, chat_id, message_id):
        """Borra ese mensaje y los siguientes (editar o regenerar)."""
        with self._db() as db:
            db.execute("DELETE FROM messages WHERE chat_id=? AND id>=?", (chat_id, message_id))
            db.execute("UPDATE chats SET summary='', summary_upto=0 WHERE id=? AND summary_upto>=?", (chat_id, message_id))

    # ---------- archivos del chat ----------
    def add_attachment(self, chat_id, attachment: dict) -> dict:
        data = {k: v for k, v in attachment.items() if k not in ("id", "reused")}
        with self._db() as db:
            aid = db.execute("INSERT INTO attachments (chat_id, kind, filename, data, created) VALUES (?,?,?,?,?)",
                             (chat_id, data["kind"], data["filename"], json.dumps(data, ensure_ascii=False), _now())).lastrowid
        return {**data, "id": aid}

    def attachments(self, chat_id) -> list:
        with self._db() as db:
            rows = db.execute("SELECT id, data FROM attachments WHERE chat_id=? AND hidden=0 ORDER BY id", (chat_id,)).fetchall()
        return [{**json.loads(r["data"]), "id": r["id"]} for r in rows]

    def hide_attachment(self, attachment_id):
        with self._db() as db:
            db.execute("UPDATE attachments SET hidden=1 WHERE id=?", (attachment_id,))

    # ---------- datos que recuerda en todos los chats ----------
    def facts(self) -> list:
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT id, text FROM facts ORDER BY id")]

    def remember(self, text: str) -> dict:
        text = " ".join((text or "").split())[:300]
        if not text:
            return {"status": "error", "message": "No hay nada que recordar"}
        with self._db() as db:
            if not db.execute("SELECT 1 FROM facts WHERE lower(text)=lower(?)", (text,)).fetchone():
                db.execute("INSERT INTO facts (text, created) VALUES (?,?)", (text, _now()))
        return {"status": "ok", "message": f"Recordado: {text}"}

    def forget(self, text: str) -> dict:
        needle = (text or "").strip().lower()
        hits = [f for f in self.facts() if needle and (needle in f["text"].lower() or f["text"].lower() in needle)]
        if not hits:
            return {"status": "error", "message": "No tengo guardado nada parecido"}
        for f in hits:
            self.delete_fact(f["id"])
        return {"status": "ok", "message": "Olvidado: " + "; ".join(f["text"] for f in hits)}

    def delete_fact(self, fact_id):
        with self._db() as db:
            db.execute("DELETE FROM facts WHERE id=?", (fact_id,))

    # ---------- exportar ----------
    def export_markdown(self, chat_id) -> str:
        chat = self.get_chat(chat_id) or {"title": NEW_TITLE}
        parts = [f"# {chat['title']}\n"]
        for m in self.messages(chat_id):
            who = "Tú" if m["role"] == "user" else "JARVIS"
            files = m["meta"].get("files") or []
            parts.append(f"**{who}** · {(m['created'] or '')[:16].replace('T', ' ')}\n\n{m['content']}"
                         + ("\n\n" + ", ".join(f"📎 {f}" for f in files) if files else "") + "\n")
        return "\n---\n\n".join(parts)
