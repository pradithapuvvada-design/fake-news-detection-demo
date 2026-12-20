"""Password hashing and JWT helpers (FR-001, NFR-S-01)."""
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=rounds)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def _encode(claims: dict, expires: timedelta) -> str:
    s = get_settings()
    claims = {**claims, "exp": datetime.now(UTC) + expires}
    return jwt.encode(claims, s.jwt_secret, algorithm=s.jwt_algorithm)


def create_access_token(subject: str, role: str) -> str:
    return _encode(
        {"sub": subject, "role": role, "type": "access"}, timedelta(minutes=get_settings().access_token_minutes)
    )


def create_refresh_token(subject: str) -> str:
    return _encode({"sub": subject, "type": "refresh"}, timedelta(days=get_settings().refresh_token_days))


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])


def new_reset_token() -> tuple[str, str]:
    """Return (raw token to e-mail, sha256 hash to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
