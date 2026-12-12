"""SQLite conversation storage."""
from __future__ import annotations
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path

# When frozen by PyInstaller, store chatbox.db next to the executable
if getattr(sys, "frozen", False):
    DB_PATH = Path(sys.executable).parent / "chatbox.db"
else:
    DB_PATH = Path(__file__).parent / "chatbox.db"


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    with _connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id        TEXT PRIMARY KEY,
                title     TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)


def create_session() -> str:
    sid = str(uuid.uuid4())
    with _connect() as con:
        con.execute(
            "INSERT INTO sessions (id, title, created_at) VALUES (?, ?, ?)",
            (sid, None, datetime.utcnow().isoformat()),
        )
    return sid


def session_exists(sid: str) -> bool:
    with _connect() as con:
        row = con.execute("SELECT 1 FROM sessions WHERE id = ?", (sid,)).fetchone()
    return row is not None


def save_message(sid: str, role: str, content: str) -> None:
    with _connect() as con:
        con.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (sid, role, content, datetime.utcnow().isoformat()),
        )
        # Auto-title: first user message (truncated)
        if role == "user":
            con.execute(
                "UPDATE sessions SET title = COALESCE(title, ?) WHERE id = ?",
                (content[:60], sid),
            )


def load_history(sid: str) -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id",
            (sid,),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in rows]


def list_sessions(limit: int = 50) -> list[dict]:
    with _connect() as con:
        rows = con.execute(
            """SELECT s.id, s.title, s.created_at,
                      COUNT(m.id) AS msg_count
               FROM sessions s
               LEFT JOIN messages m ON m.session_id = s.id
               GROUP BY s.id
               ORDER BY s.created_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_session(sid: str) -> None:
    with _connect() as con:
        con.execute("DELETE FROM messages WHERE session_id = ?", (sid,))
        con.execute("DELETE FROM sessions WHERE id = ?", (sid,))
