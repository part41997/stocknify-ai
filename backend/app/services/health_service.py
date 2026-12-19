"""Readiness checks for API dependencies."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.common import HealthComponent, HealthResponse
from app.services.ollama_service import OllamaService

logger = get_logger(__name__)


class HealthService:
    def __init__(self, settings: Settings, ollama_service: OllamaService) -> None:
        self.settings = settings
        self.ollama_service = ollama_service

    async def check(self, session: AsyncSession | None = None) -> HealthResponse:
        components = [
            await self._check_database(session),
            await self._check_ollama(),
            self._check_scheduler(),
        ]
        overall = "ok" if all(item.status in {"ok", "configured", "unavailable"} for item in components) else "degraded"
        if any(item.status == "error" for item in components):
            overall = "degraded"

        return HealthResponse(
            status=overall,
            app=self.settings.app_name,
            environment=self.settings.app_env,
            version=__version__,
            components=components,
        )

    async def _check_database(self, session: AsyncSession | None) -> HealthComponent:
        if session is None:
            return HealthComponent(name="database", status="unavailable", detail="No session provided")
        try:
            await session.execute(text("SELECT 1"))
            return HealthComponent(name="database", status="ok")
        except Exception as exc:  # noqa: BLE001 - health checks must never crash the API
            logger.warning("database_health_failed", error=str(exc))
            return HealthComponent(name="database", status="unavailable", detail="PostgreSQL is not reachable")

    async def _check_ollama(self) -> HealthComponent:
        reachable = await self.ollama_service.is_available()
        if reachable:
            return HealthComponent(name="ollama", status="ok", detail=self.settings.ollama_model)
        return HealthComponent(
            name="ollama",
            status="unavailable",
            detail="Local Ollama is optional until AI research is enabled",
        )

    def _check_scheduler(self) -> HealthComponent:
        from app.scheduler.runner import scheduler

        if not self.settings.scheduler_enabled:
            return HealthComponent(name="scheduler", status="disabled")
        if scheduler.running:
            return HealthComponent(name="scheduler", status="ok", detail="Asia/Kolkata")
        return HealthComponent(name="scheduler", status="configured", detail="Scheduler is enabled but not running")
