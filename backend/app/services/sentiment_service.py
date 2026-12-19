"""Public social sentiment analysis service."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.research.social.agent import SocialSentimentAgent
from app.research.social.repository import SocialRepository
from app.schemas.common import CapabilityStatus
from app.services.ollama_service import OllamaService

logger = get_logger(__name__)


class SentimentService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        agent: SocialSentimentAgent | None = None,
        ollama: OllamaService | None = None,
    ) -> None:
        self.session = session
        self.agent = agent or SocialSentimentAgent(ollama=ollama)

    async def get_sentiment(
        self,
        symbol: str,
        *,
        company_name: str | None = None,
        exchange: str = "NSE",
    ) -> dict:
        name = company_name
        if not name and self.session is not None:
            try:
                name = await SocialRepository(self.session).lookup_company_name(symbol, exchange)
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("sentiment_db_lookup_failed", error=str(exc))
                await self.session.rollback()
        report = await self.agent.analyse(symbol, name)
        persisted = False
        if self.session is not None:
            persisted = await self._persist(symbol, exchange, name, report)
        report["persisted"] = persisted
        return report

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="social_sentiment",
            status="ready",
            message=(
                "Searches Reddit and other configured public discussion providers, "
                "classifies sentiment, and scores source reliability. "
                "Social claims are never treated as verified facts. "
                "Denied or unavailable sources are recorded."
            ),
        )

    async def _persist(self, symbol: str, exchange: str, name: str | None, report: dict) -> bool:
        if self.session is None:
            return False
        repository = SocialRepository(self.session)
        try:
            stock = await repository.get_or_create_stock(symbol, exchange, name)
            written = 0
            if report.get("posts") or report.get("source_status"):
                written = await repository.save_research(stock.id, report)
            for platform, meta in (report.get("source_status") or {}).items():
                await repository.log_collection(
                    source_name=platform,
                    status=_log_status(meta.get("status")),
                    stock_id=stock.id,
                    fetched=int(meta.get("posts") or 0),
                    written=written,
                    error_message=meta.get("error"),
                    meta={"llm_status": report.get("llm_status"), "claims_verified": False},
                )
            await self.session.commit()
            return True
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("sentiment_persist_failed", error=str(exc))
            await self.session.rollback()
            return False


def _log_status(status: str | None) -> str:
    mapping = {
        "ok": "complete",
        "partial": "partial",
        "access_denied": "denied",
        "unavailable": "failed",
        "not_configured": "skipped",
    }
    return mapping.get(status or "", "failed")
