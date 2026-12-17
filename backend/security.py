"""Password hashing and JWT access token utilities."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from backend.config import get_settings


def hash_password(password: str) -> str:
    """Hash a password with bcrypt and a per-password salt."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Passwords must be at most 72 UTF-8 bytes for bcrypt.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password, returning false for malformed hashes or unsupported lengths."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        return False


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    """Create a signed JWT with subject, role, issue, and expiration claims."""
    settings = get_settings()
    expires_in = settings.access_token_minutes * 60
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user_id), "role": role, "type": "access", "iat": now,
         "exp": now + timedelta(seconds=expires_in)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_in
