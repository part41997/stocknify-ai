"""Company news research service."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.research.news.agent import NewsResearchAgent
from app.research.news.repository import NewsRepository
from app.schemas.common import CapabilityStatus
from app.services.ollama_service import OllamaService

logger = get_logger(__name__)


class NewsService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        agent: NewsResearchAgent | None = None,
        ollama: OllamaService | None = None,
    ) -> None:
        self.session = session
        self.agent = agent or NewsResearchAgent(ollama=ollama)

    async def research(
        self,
        symbol: str,
        *,
        company_name: str | None = None,
        exchange: str = "NSE",
    ) -> dict:
        name = company_name
        if not name and self.session is not None:
            try:
                name = await NewsRepository(self.session).lookup_company_name(symbol, exchange)
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("news_db_lookup_failed", error=str(exc))
                await self.session.rollback()
        report = await self.agent.research(symbol, name)
        persisted = False
        if self.session is not None:
            persisted = await self._persist(symbol, exchange, name, report)
        report["persisted"] = persisted
        return report

    async def list_news(self, symbol: str) -> dict:
        return await self.research(symbol)

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="company_news",
            status="ready",
            message=(
                "Collects Google News RSS for the last 24 hours and 7 days, "
                "deduplicates articles, and labels sentiment, relevance, events, and rumours. "
                "Unavailable sources are recorded. Missing articles are never invented."
            ),
        )

    async def _persist(self, symbol: str, exchange: str, name: str | None, report: dict) -> bool:
        if self.session is None:
            return False
        repository = NewsRepository(self.session)
        try:
            stock = await repository.get_or_create_stock(symbol, exchange, name)
            written = 0
            if report.get("articles"):
                written = await repository.save_research(stock.id, report)
            await repository.log_collection(
                status=_log_status(report.get("collection_status")),
                stock_id=stock.id,
                fetched=int((report.get("counts") or {}).get("fetched") or 0),
                written=written,
                error_message="; ".join(report.get("errors") or []) or None,
                meta={"source_status": report.get("source_status"), "llm_status": report.get("llm_status")},
            )
            await self.session.commit()
            return True
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("news_persist_failed", error=str(exc))
            await self.session.rollback()
            return False


def _log_status(status: str | None) -> str:
    mapping = {
        "ok": "complete",
        "partial": "partial",
        "access_denied": "denied",
        "unavailable": "failed",
    }
    return mapping.get(status or "", "failed")
