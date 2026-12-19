"""Authentication dependency and credential verification."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request, WebSocket
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import COOKIE_NAME, decode_access_token, hash_password, verify_password
from app.models.user import AppUser

_runtime_password_hash: str | None = None


@dataclass(frozen=True)
class AuthUser:
    username: str


def runtime_password_hash(settings: Settings | None = None) -> str:
    global _runtime_password_hash
    cfg = settings or get_settings()
    if cfg.auth_password_hash:
        return cfg.auth_password_hash
    if _runtime_password_hash is None:
        if not cfg.auth_password:
            raise AppError(
                "Authentication is enabled but AUTH_PASSWORD or AUTH_PASSWORD_HASH is not set.",
                status_code=503,
                code="auth_not_configured",
            )
        _runtime_password_hash = hash_password(cfg.auth_password)
    return _runtime_password_hash


def reset_runtime_password_hash() -> None:
    global _runtime_password_hash
    _runtime_password_hash = None


async def authenticate_credentials(
    username: str,
    password: str,
    session: AsyncSession | None = None,
    settings: Settings | None = None,
) -> AuthUser:
    cfg = settings or get_settings()
    expected_user = cfg.auth_username
    stored_hash = runtime_password_hash(cfg)

    if session is not None:
        try:
            row = await session.scalar(select(AppUser).where(AppUser.username == expected_user))
            if row is not None and row.is_active:
                stored_hash = row.password_hash
        except Exception:
            stored_hash = runtime_password_hash(cfg)

    if username != expected_user or not verify_password(password, stored_hash):
        raise AppError("Invalid username or password.", status_code=401, code="invalid_credentials")
    return AuthUser(username=expected_user)


def extract_token(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip() or None
    cookie = request.cookies.get(COOKIE_NAME)
    return cookie or None


def extract_websocket_token(websocket: WebSocket) -> str | None:
    header = websocket.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip() or None
    cookie = websocket.cookies.get(COOKIE_NAME)
    if cookie:
        return cookie
    token = websocket.query_params.get("token")
    return token or None


async def require_user(request: Request) -> AuthUser:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthUser(username=settings.auth_username or "local")
    token = extract_token(request)
    if not token:
        raise AppError("Authentication required.", status_code=401, code="unauthenticated")
    payload = decode_access_token(token, settings)
    username = str(payload["sub"])
    if username != settings.auth_username:
        raise AppError("Authentication required.", status_code=401, code="unauthenticated")
    return AuthUser(username=username)


async def require_websocket_user(websocket: WebSocket) -> AuthUser:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthUser(username=settings.auth_username or "local")
    token = extract_websocket_token(websocket)
    if not token:
        raise AppError("Authentication required.", status_code=401, code="unauthenticated")
    payload = decode_access_token(token, settings)
    username = str(payload["sub"])
    if username != settings.auth_username:
        raise AppError("Authentication required.", status_code=401, code="unauthenticated")
    return AuthUser(username=username)
