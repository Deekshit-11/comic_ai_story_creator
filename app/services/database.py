"""
database.py — SQLite story persistence.
"""

import sqlite3
import json
import os
from datetime import datetime

DB_PATH = "app/data/stories.db"


class StoryDatabase:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS stories (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_prompt TEXT    NOT NULL,
                    title       TEXT,
                    style       TEXT    DEFAULT 'epic',
                    tone        TEXT    DEFAULT 'formal',
                    num_panels  INTEGER DEFAULT 4,
                    panels_json TEXT    NOT NULL,
                    created_at  TEXT    DEFAULT (datetime('now')),
                    updated_at  TEXT    DEFAULT (datetime('now')),
                    favorited   INTEGER DEFAULT 0,
                    rating      INTEGER DEFAULT 0,
                    tags        TEXT    DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS interactions (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    story_id   INTEGER REFERENCES stories(id),
                    action     TEXT,
                    timestamp  TEXT DEFAULT (datetime('now')),
                    metadata   TEXT DEFAULT ''
                );
            """)

    def save_story(self, prompt: str, panels: list, style: str = "epic", tone: str = "formal") -> int:
        title = f"{style.capitalize()} | {prompt[:40]}..."
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO stories (user_prompt, title, style, tone, num_panels, panels_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (prompt, title, style, tone, len(panels), json.dumps(panels)),
            )
            return cur.lastrowid

    def get_story(self, story_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["panels"] = json.loads(d.pop("panels_json", "[]"))
        return d

    def list_stories(self, limit: int = 50, offset: int = 0) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id,user_prompt,title,style,tone,num_panels,created_at,favorited,rating "
                "FROM stories ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [dict(r) for r in rows]

    def search_stories(self, query: str) -> list[dict]:
        like = f"%{query}%"
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id,user_prompt,title,style,tone,created_at "
                "FROM stories WHERE user_prompt LIKE ? OR title LIKE ? "
                "ORDER BY created_at DESC LIMIT 20",
                (like, like),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_story(self, story_id: int, **kwargs) -> bool:
        allowed = {"title", "favorited", "rating", "tags"}
        fields  = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return False
        set_clause = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [datetime.now().isoformat(), story_id]
        with self._connect() as conn:
            conn.execute(
                f"UPDATE stories SET {set_clause}, updated_at=? WHERE id=?", vals
            )
        return True

    def delete_story(self, story_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM stories WHERE id=?", (story_id,))
        return True

    def get_stats(self) -> dict:
        with self._connect() as conn:
            total     = conn.execute("SELECT COUNT(*) FROM stories").fetchone()[0]
            favorited = conn.execute("SELECT COUNT(*) FROM stories WHERE favorited=1").fetchone()[0]
        return {
            "total_stories":    total,
            "favorited_stories": favorited,
            "db_file":          os.path.abspath(self.db_path),
        }


# Singleton helper
_db_instance: StoryDatabase | None = None

def get_db() -> StoryDatabase:
    global _db_instance
    if _db_instance is None:
        _db_instance = StoryDatabase()
    return _db_instance
