"""Password hashing and JWT helpers for personal-use authentication."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError

COOKIE_NAME = "stocknify_session"
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    if not password or len(password) < 10:
        raise AppError("Password must be at least 10 characters.", status_code=400, code="weak_password")
    if len(password.encode("utf-8")) > 72:
        raise AppError("Password is too long.", status_code=400, code="weak_password")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(username: str, settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=cfg.jwt_expire_minutes)).timestamp()),
        "typ": "access",
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.jwt_secret, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AppError("Session expired. Sign in again.", status_code=401, code="session_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError("Invalid session.", status_code=401, code="invalid_session") from exc
    if payload.get("typ") != "access" or not payload.get("sub"):
        raise AppError("Invalid session.", status_code=401, code="invalid_session")
    return payload
