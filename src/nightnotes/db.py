"""SQLite storage layer for nightnotes (users, sessions, notes)."""

from __future__ import annotations

import sqlite3
import time

SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_user ON notes(user_id);
"""


class Database:
    """Thin wrapper around a sqlite3 connection with nightnotes queries."""

    def __init__(self, path: str = "nightnotes.db") -> None:
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- users ------------------------------------------------------------
    def create_user(self, username: str, password_hash: str, salt: str) -> int | None:
        """Insert a user; return the new id, or None if the username is taken."""
        try:
            cur = self.conn.execute(
                "INSERT INTO users (username, password_hash, salt, created_at)"
                " VALUES (?, ?, ?, ?)",
                (username, password_hash, salt, time.time()),
            )
            self.conn.commit()
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None

    def get_user_by_username(self, username: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    # -- sessions ----------------------------------------------------------
    def create_session(self, token: str, user_id: int) -> None:
        now = time.time()
        self.conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at)"
            " VALUES (?, ?, ?, ?)",
            (token, user_id, now, now + SESSION_TTL_SECONDS),
        )
        self.conn.commit()

    def get_session_user_id(self, token: str) -> int | None:
        """Return the user id for a live session token, else None."""
        if not token:
            return None
        row = self.conn.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token = ?", (token,)
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] < time.time():
            self.delete_session(token)
            return None
        return int(row["user_id"])

    def delete_session(self, token: str) -> None:
        self.conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        self.conn.commit()

    # -- notes -------------------------------------------------------------
    def create_note(self, user_id: int, title: str, body: str) -> dict:
        now = time.time()
        cur = self.conn.execute(
            "INSERT INTO notes (user_id, title, body, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, title, body, now, now),
        )
        self.conn.commit()
        return self.get_note(user_id, int(cur.lastrowid))

    def list_notes(self, user_id: int, query: str | None = None) -> list[dict]:
        if query:
            like = f"%{query}%"
            rows = self.conn.execute(
                "SELECT * FROM notes WHERE user_id = ?"
                " AND (title LIKE ? OR body LIKE ?)"
                " ORDER BY updated_at DESC",
                (user_id, like, like),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM notes WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_note(self, user_id: int, note_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, user_id)
        ).fetchone()
        return dict(row) if row else None

    def update_note(
        self, user_id: int, note_id: int, title: str, body: str
    ) -> dict | None:
        cur = self.conn.execute(
            "UPDATE notes SET title = ?, body = ?, updated_at = ?"
            " WHERE id = ? AND user_id = ?",
            (title, body, time.time(), note_id, user_id),
        )
        self.conn.commit()
        if cur.rowcount == 0:
            return None
        return self.get_note(user_id, note_id)

    def delete_note(self, user_id: int, note_id: int) -> bool:
        cur = self.conn.execute(
            "DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, user_id)
        )
        self.conn.commit()
        return cur.rowcount > 0
