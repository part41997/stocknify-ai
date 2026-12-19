"""Research job API service."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.providers.registry import get_provider
from app.research.jobs import job_store
from app.research.orchestrator import ResearchOrchestrator
from app.research.report import ResearchReportBuilder
from app.research.repository import ResearchRepository
from app.research.stock_agent import StockResearchAgent
from app.research.validation import ValidationAgent
from app.schemas.common import CapabilityStatus
from app.services.financial_service import FinancialService
from app.services.news_service import NewsService
from app.services.ollama_service import OllamaService
from app.services.prediction_service import PredictionService
from app.services.sentiment_service import SentimentService
from app.services.technical_service import TechnicalService

logger = get_logger(__name__)


class ResearchService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        ollama: OllamaService | None = None,
        orchestrator: ResearchOrchestrator | None = None,
        store=None,
    ) -> None:
        self.session = session
        self.ollama = ollama
        self.settings = get_settings()
        self.store = store or job_store
        self.orchestrator = orchestrator or self._build_orchestrator(session, ollama)
        if self.orchestrator.job_store is None:
            self.orchestrator.job_store = self.store

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="research_orchestrator",
            status="ready",
            message=(
                "Coordinates stock, fundamental, news, social, technical, prediction, and validation agents. "
                "Unavailable agents are isolated. Ollama may explain evidence but never changes ML probabilities."
            ),
        )

    def create_job(self, query: str, exchange: str = "NSE") -> dict[str, Any]:
        return self.store.create(query=query, exchange=exchange)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return self.store.get(job_id)

    async def run_job(self, job_id: str, query: str, exchange: str = "NSE") -> dict[str, Any]:
        self.store.mark_running(job_id, "resolve_stock")
        try:
            result = await self.orchestrator.run(query, exchange, job_id=job_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("research_job_failed", job_id=job_id, error=str(exc))
            return self.store.finish(
                job_id,
                status="FAILED",
                report=None,
                warnings=[str(exc)],
                coverage=None,
                error_message=str(exc),
            )
        persisted = await self._persist(job_id, result)
        report = result.get("report")
        if isinstance(report, dict):
            report["persisted"] = persisted
        finished = self.store.finish(
            job_id,
            status=result["status"],
            report=report,
            warnings=result.get("warnings") or [],
            coverage=result.get("coverage"),
            error_message=result.get("error_message"),
            persisted=persisted,
        )
        self.store.update(job_id, freshness=result.get("freshness"), symbol=result.get("symbol"))
        return self.store.get(job_id) or finished

    async def latest_report(self, symbol: str, exchange: str = "NSE") -> dict[str, Any] | None:
        if self.session is None:
            return None
        try:
            row = await ResearchRepository(self.session).latest_report(symbol, exchange)
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("research_report_read_failed", error=str(exc))
            await self.session.rollback()
            return None
        if row is None:
            return None
        payload = dict(row.content)
        payload["report_id"] = str(row.id)
        payload["persisted"] = True
        return payload

    async def _persist(self, job_id: str, result: dict[str, Any]) -> bool:
        if self.session is None:
            return False
        repository = ResearchRepository(self.session)
        job = self.store.get(job_id) or {}
        try:
            stock = None
            report_row = None
            if result.get("symbol"):
                stock_info = ((result.get("bundle") or {}).get("stock")) or {}
                stock = await repository.get_or_create_stock(
                    result["symbol"],
                    result.get("exchange") or "NSE",
                    stock_info.get("name"),
                    stock_info.get("sector"),
                )
            if stock is not None and result.get("report") and result.get("status") != "FAILED":
                report_row = await repository.save_report(
                    stock.id,
                    result["report"],
                    llm_model=self.settings.ollama_model if (result.get("report") or {}).get("llm_status") == "ok" else None,
                )
            job.update(
                {
                    "status": result["status"],
                    "symbol": result.get("symbol"),
                    "coverage": result.get("coverage"),
                    "warnings": result.get("warnings"),
                    "stock_id": str(stock.id) if stock is not None else None,
                    "report_id": str(report_row.id) if report_row is not None else None,
                    "finished_at": job.get("finished_at"),
                }
            )
            await repository.save_job({**job, "id": job_id, "query": job.get("query") or result.get("symbol")})
            await self.session.commit()
            return True
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("research_persist_failed", error=str(exc))
            await self.session.rollback()
            return False

    def _build_orchestrator(
        self,
        session: AsyncSession | None,
        ollama: OllamaService | None,
    ) -> ResearchOrchestrator:
        provider = get_provider()
        return ResearchOrchestrator(
            stock_agent=StockResearchAgent(provider, session, daily_stale_days=self.settings.market_data_daily_stale_days),
            financial_service=FinancialService(session=session),
            news_service=NewsService(session=session, ollama=ollama),
            sentiment_service=SentimentService(session=session, ollama=ollama),
            technical_service=TechnicalService(session=session, provider=provider),
            prediction_service=PredictionService(session=session, provider=provider),
            validation_agent=ValidationAgent(),
            report_builder=ResearchReportBuilder(ollama),
            job_store=self.store,
        )


async def run_research_job(job_id: str, query: str, exchange: str, ollama: OllamaService) -> None:
    """Run a job on a fresh session so request-scoped sessions can close."""

    async with AsyncSessionLocal() as session:
        service = ResearchService(session=session, ollama=ollama)
        await service.run_job(job_id, query, exchange)
