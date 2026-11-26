"""Authentication helpers: salted PBKDF2 password hashing and session tokens."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

PBKDF2_ITERATIONS = 200_000
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Hash a password with PBKDF2-HMAC-SHA256. Returns (hash_hex, salt_hex)."""
    if salt_hex is None:
        salt = secrets.token_bytes(16)
        salt_hex = salt.hex()
    else:
        salt = bytes.fromhex(salt_hex)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return digest.hex(), salt_hex


def verify_password(password: str, expected_hash_hex: str, salt_hex: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    candidate, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(candidate, expected_hash_hex)


def new_token() -> str:
    """Create a fresh opaque session token."""
    return secrets.token_urlsafe(32)


def validate_username(username: str) -> str | None:
    """Return an error message if the username is invalid, else None."""
    if not isinstance(username, str) or not _USERNAME_RE.match(username):
        return "Username must be 3-32 characters: letters, digits, '.', '-' or '_'."
    return None


def validate_password(password: str) -> str | None:
    """Return an error message if the password is invalid, else None."""
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 256:
        return "Password must be at most 256 characters long."
    return None
