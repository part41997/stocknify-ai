"""Personal-use login, session, and logout routes."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session_dep
from app.core.auth import AuthUser, authenticate_credentials, require_user, runtime_password_hash
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import COOKIE_NAME, create_access_token
from app.models.user import AppUser
from app.schemas.auth import LoginRequest, SessionResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookie_kwargs() -> dict:
    settings = get_settings()
    return {
        "key": COOKIE_NAME,
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "max_age": settings.jwt_expire_minutes * 60,
        "path": "/",
    }


def _session_payload(username: str) -> SessionResponse:
    settings = get_settings()
    token = create_access_token(username, settings)
    return SessionResponse(
        username=username,
        access_token=token,
        expires_in=settings.jwt_expire_minutes * 60,
    )


async def _persist_user(session: AsyncSession, username: str, password_hash: str) -> None:
    try:
        row = await session.scalar(select(AppUser).where(AppUser.username == username))
        if row is None:
            session.add(AppUser(username=username, password_hash=password_hash, is_active=True))
        elif row.password_hash != password_hash:
            row.password_hash = password_hash
        await session.commit()
    except Exception:
        await session.rollback()


@router.post("/login", response_model=SessionResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(db_session_dep),
) -> SessionResponse:
    settings = get_settings()
    user = await authenticate_credentials(payload.username, payload.password, session=session, settings=settings)
    await _persist_user(session, user.username, runtime_password_hash(settings))
    body = _session_payload(user.username)
    response.set_cookie(value=body.access_token, **_cookie_kwargs())
    return body


@router.get("/me", response_model=SessionResponse)
async def me(user: AuthUser = Depends(require_user)) -> SessionResponse:
    return _session_payload(user.username)


@router.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.get("/session")
async def session_status(request: Request) -> dict[str, bool | str | None]:
    settings = get_settings()
    if not settings.auth_enabled:
        return {"authenticated": True, "username": settings.auth_username}
    try:
        user = await require_user(request)
    except AppError:
        return {"authenticated": False, "username": None}
    return {"authenticated": True, "username": user.username}
