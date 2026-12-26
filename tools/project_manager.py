import sqlite3
import os
from datetime import datetime
from core.app_paths import get_data_dir

DB_PATH = os.path.join(get_data_dir(), "jarvis_projects.db")


class ProjectManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                name TEXT PRIMARY KEY,
                description TEXT,
                status TEXT DEFAULT 'activo',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def create_project(self, name: str, description: str = "") -> dict:
        try:
            conn = sqlite3.connect(self.db_path)
            now = datetime.now().isoformat()
            conn.execute(
                "INSERT INTO projects (name, description, status, created_at, updated_at) VALUES (?, ?, 'activo', ?, ?)",
                (name, description, now, now)
            )
            conn.commit()
            conn.close()
            return {"status": "ok", "message": f"Proyecto '{name}' creado"}
        except sqlite3.IntegrityError:
            return {"status": "error", "message": f"Ya existe un proyecto llamado '{name}'"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_projects(self) -> dict:
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT name, description, status, updated_at FROM projects ORDER BY updated_at DESC"
        ).fetchall()
        conn.close()
        projects = [
            {"name": r[0], "description": r[1], "status": r[2], "updated_at": r[3]}
            for r in rows
        ]
        return {"status": "ok", "projects": projects}

    def update_project_status(self, name: str, status: str) -> dict:
        conn = sqlite3.connect(self.db_path)
        cur = conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE name = ?",
            (status, datetime.now().isoformat(), name)
        )
        conn.commit()
        affected = cur.rowcount
        conn.close()
        if affected == 0:
            return {"status": "error", "message": f"No se encontró un proyecto llamado '{name}'"}
        return {"status": "ok", "message": f"Proyecto '{name}' actualizado a estado '{status}'"}
