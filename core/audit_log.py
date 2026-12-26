import sqlite3
import os
import json
from datetime import datetime
from core.app_paths import get_data_dir

DB_PATH = os.path.join(get_data_dir(), "jarvis_memory.db")


class AuditLogger:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_name TEXT,
                tool_input TEXT,
                result TEXT,
                timestamp TEXT
            )
        """)
        conn.commit()
        conn.close()

    def log(self, tool_name: str, tool_input: dict, result: dict):
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO audit_log (tool_name, tool_input, result, timestamp) VALUES (?, ?, ?, ?)",
            (tool_name, json.dumps(tool_input, default=str), json.dumps(result, default=str), datetime.now().isoformat())
        )
        conn.commit()
        conn.close()

    def get_recent(self, limit: int = 10) -> list:
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT tool_name, tool_input, result, timestamp FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        conn.close()
        return [
            {"tool_name": r[0], "tool_input": json.loads(r[1]), "result": json.loads(r[2]), "timestamp": r[3]}
            for r in rows
        ]
