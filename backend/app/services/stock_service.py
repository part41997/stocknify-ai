"""Stock search and master-data service."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError
from app.providers.registry import get_provider
from app.schemas.common import CapabilityStatus
from app.schemas.stock import StockSearchQuery, StockSummary
from app.services.collector import MarketDataCollector
from app.services.market_repository import MarketDataRepository

logger = get_logger(__name__)


class StockService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        provider: MarketDataProvider | None = None,
    ) -> None:
        self.session = session
        self.provider = provider or get_provider()

    async def search(self, query: StockSearchQuery) -> list[StockSummary]:
        hits = await self._search_hits(query, persist=self.session is not None)
        return [
            StockSummary(symbol=hit.symbol, exchange=hit.exchange, name=hit.name, sector=hit.sector)
            for hit in hits
        ]

    async def _search_hits(self, query: StockSearchQuery, *, persist: bool):
        repository = MarketDataRepository(self.session) if persist and self.session is not None else None
        collector = MarketDataCollector(self.provider, repository)
        try:
            hits = await collector.search_stock(query.q, query.exchange)
            if repository is not None and self.session is not None:
                await self.session.commit()
            return hits
        except ProviderError:
            return []
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("stock_search_persist_failed", error=str(exc))
            if self.session is not None:
                await self.session.rollback()
            if persist:
                return await self._search_hits(query, persist=False)
            return []

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="stock_search",
            status="ready",
            message=(
                "Search uses the configured provider abstraction. "
                "Yahoo Finance is unofficial and not guaranteed real-time."
            ),
        )
