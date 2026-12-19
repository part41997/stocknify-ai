"""FastAPI application entrypoint."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app import __version__
from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware
from app.scheduler.runner import recover_missed_jobs, shutdown_scheduler, start_scheduler

settings = get_settings()
configure_logging(settings)
logger = get_logger(__name__)


def validate_runtime_settings() -> None:
    if settings.trading_enabled:
        raise RuntimeError("Automatic trading is disabled in Stocknify AI.")
    if "*" in settings.backend_cors_origins:
        raise RuntimeError("Wildcard CORS origins are not allowed.")
    if settings.is_production:
        if settings.app_debug:
            raise RuntimeError("APP_DEBUG must be false in production.")
        if len(settings.jwt_secret) < 32 or settings.jwt_secret.startswith("dev-only"):
            raise RuntimeError("Set a strong JWT_SECRET before production deployment.")
        if settings.auth_enabled and not settings.auth_password and not settings.auth_password_hash:
            raise RuntimeError("Set AUTH_PASSWORD or AUTH_PASSWORD_HASH before production deployment.")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
        return response


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    validate_runtime_settings()
    logger.info("application_starting", app=settings.app_name, env=settings.app_env)
    start_scheduler(settings)
    recovery_task = asyncio.create_task(recover_missed_jobs())
    yield
    recovery_task.cancel()
    shutdown_scheduler()
    logger.info("application_stopped")


def create_app() -> FastAPI:
    docs_url = "/docs" if settings.is_development else None
    redoc_url = "/redoc" if settings.is_development else None
    application = FastAPI(
        title=settings.app_name,
        version=__version__,
        debug=settings.app_debug,
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url="/openapi.json" if settings.is_development else None,
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RateLimitMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.backend_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )
    register_exception_handlers(application)
    application.include_router(api_router)

    @application.get("/")
    async def root() -> dict[str, str]:
        payload = {
            "app": settings.app_name,
            "health": f"{settings.api_v1_prefix}/health",
        }
        if settings.is_development:
            payload["docs"] = "/docs"
        return payload

    return application


app = create_app()
