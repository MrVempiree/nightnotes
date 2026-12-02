"""REST API logic for nightnotes.

Every function returns ``(status_code, payload_dict)`` and works directly
against a :class:`~nightnotes.db.Database`, so the whole API surface can be
unit-tested without starting an HTTP server.
"""

from __future__ import annotations

from . import auth
from .db import Database
from .ratelimit import LoginRateLimiter

MAX_TITLE_LENGTH = 200
MAX_BODY_LENGTH = 20_000


def _error(status: int, message: str) -> tuple[int, dict]:
    return status, {"error": message}


def _public_note(note: dict) -> dict:
    return {
        "id": note["id"],
        "title": note["title"],
        "body": note["body"],
        "created_at": note["created_at"],
        "updated_at": note["updated_at"],
    }


def _require_user(db: Database, token: str | None) -> int | None:
    return db.get_session_user_id(token or "")


def _validate_note_fields(payload: dict) -> tuple[str, str] | tuple[int, dict]:
    title = payload.get("title", "")
    body = payload.get("body", "")
    if not isinstance(title, str) or not title.strip():
        return _error(400, "Title is required.")
    if len(title) > MAX_TITLE_LENGTH:
        return _error(400, f"Title must be at most {MAX_TITLE_LENGTH} characters.")
    if not isinstance(body, str):
        return _error(400, "Body must be text.")
    if len(body) > MAX_BODY_LENGTH:
        return _error(400, f"Body must be at most {MAX_BODY_LENGTH} characters.")
    return title.strip(), body


def register(db: Database, payload: dict) -> tuple[int, dict]:
    username = payload.get("username", "")
    password = payload.get("password", "")
    err = auth.validate_username(username) or auth.validate_password(password)
    if err:
        return _error(400, err)
    password_hash, salt = auth.hash_password(password)
    user_id = db.create_user(username, password_hash, salt)
    if user_id is None:
        return _error(409, "That username is already taken.")
    token = auth.new_token()
    db.create_session(token, user_id)
    return 201, {"token": token, "username": username}


def login(
    db: Database,
    payload: dict,
    limiter: LoginRateLimiter | None = None,
) -> tuple[int, dict]:
    username = payload.get("username", "")
    password = payload.get("password", "")
    key = username if isinstance(username, str) and username else "__anonymous__"
    if limiter is not None and limiter.is_locked(key):
        return (
            429,
            {
                "error": "Too many failed login attempts. "
                f"Try again in {limiter.retry_after_seconds(key)} seconds."
            },
        )
    user = db.get_user_by_username(username) if isinstance(username, str) else None
    if user is None or not auth.verify_password(
        password if isinstance(password, str) else "",
        user["password_hash"],
        user["salt"],
    ):
        if limiter is not None:
            limiter.record_failure(key)
        return _error(401, "Invalid username or password.")
    if limiter is not None:
        limiter.record_success(key)
    token = auth.new_token()
    db.create_session(token, user["id"])
    return 200, {"token": token, "username": user["username"]}


def logout(db: Database, token: str | None) -> tuple[int, dict]:
    if token:
        db.delete_session(token)
    return 200, {"ok": True}


def me(db: Database, token: str | None) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    user = db.get_user_by_id(user_id)
    if user is None:
        # The session outlived its user row (user deleted after login):
        # subscripting None used to raise TypeError out of the handler.
        # Drop the stale session and report the caller as signed out.
        if token:
            db.delete_session(token)
        return _error(401, "Not signed in.")
    return 200, {"username": user["username"]}


def create_note(db: Database, token: str | None, payload: dict) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    fields = _validate_note_fields(payload)
    if isinstance(fields[0], int):
        return fields  # type: ignore[return-value]
    title, body = fields
    note = db.create_note(user_id, title, body)
    return 201, {"note": _public_note(note)}


def list_notes(
    db: Database, token: str | None, query: str | None = None
) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    notes = db.list_notes(user_id, query or None)
    return 200, {"notes": [_public_note(n) for n in notes]}


def get_note(db: Database, token: str | None, note_id: int) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    note = db.get_note(user_id, note_id)
    if note is None:
        return _error(404, "Note not found.")
    return 200, {"note": _public_note(note)}


def update_note(
    db: Database, token: str | None, note_id: int, payload: dict
) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    fields = _validate_note_fields(payload)
    if isinstance(fields[0], int):
        return fields  # type: ignore[return-value]
    title, body = fields
    note = db.update_note(user_id, note_id, title, body)
    if note is None:
        return _error(404, "Note not found.")
    return 200, {"note": _public_note(note)}


def delete_note(db: Database, token: str | None, note_id: int) -> tuple[int, dict]:
    user_id = _require_user(db, token)
    if user_id is None:
        return _error(401, "Not signed in.")
    if not db.delete_note(user_id, note_id):
        return _error(404, "Note not found.")
    return 200, {"ok": True}
