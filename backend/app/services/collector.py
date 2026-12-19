"""Collect, normalize, and persist market data through a provider."""

import asyncio
from datetime import date, datetime, timezone

from app.core.logging import get_logger
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError
from app.providers.tickers import INDEX_UNIVERSE
from app.providers.types import CandleBatch, StockSearchHit
from app.services.market_repository import MarketDataRepository

logger = get_logger(__name__)
UTC = timezone.utc


class MarketDataCollector:
    def __init__(self, provider: MarketDataProvider, repository: MarketDataRepository | None = None) -> None:
        self.provider = provider
        self.repository = repository

    async def search_stock(self, query: str, exchange: str | None = None) -> list[StockSearchHit]:
        hits = await asyncio.to_thread(self.provider.search_stock, query, exchange)
        if self.repository is not None:
            for hit in hits:
                await self.repository.upsert_stock_from_hit(hit)
        return hits

    async def collect_historical_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        return await self._collect_prices(
            symbol,
            exchange,
            interval=interval,
            start=start,
            end=end,
            intraday=False,
        )

    async def collect_intraday_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "5m",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        return await self._collect_prices(
            symbol,
            exchange,
            interval=interval,
            start=start,
            end=end,
            intraday=True,
        )

    async def collect_market_indices(self, *, interval: str = "1d") -> dict[str, CandleBatch]:
        started_at = datetime.now(tz=UTC)
        batches = await asyncio.to_thread(self.provider.get_market_indices, interval=interval)
        if self.repository is None:
            return batches

        for code, batch in batches.items():
            meta = INDEX_UNIVERSE[code]
            stock = await self.repository.upsert_stock_from_hit(
                StockSearchHit(
                    symbol=code,
                    exchange=meta["exchange"],
                    name=meta["name"],
                    provider_symbol=meta["yahoo"],
                    instrument_type="index",
                )
            )
            written = await self.repository.save_candles(stock.id, batch.candles)
            await self.repository.log_collection(
                provider=batch.provider,
                operation="collect_index",
                status=batch.quality_status,
                stock_id=stock.id,
                fetched=len(batch.candles) + batch.skipped_incomplete,
                written=written,
                started_at=started_at,
                meta={"interval": interval, "stale": batch.is_stale, "disclaimer": batch.disclaimer},
            )
        return batches

    async def _collect_prices(
        self,
        symbol: str,
        exchange: str,
        *,
        interval: str,
        start: date | None,
        end: date | None,
        intraday: bool,
    ) -> CandleBatch:
        started_at = datetime.now(tz=UTC)
        operation = "collect_intraday" if intraday else "collect_history"
        try:
            info = await asyncio.to_thread(self.provider.get_stock_info, symbol, exchange)
            if intraday:
                batch = await asyncio.to_thread(
                    self.provider.get_intraday_prices,
                    symbol,
                    exchange,
                    interval=interval,
                    start=start,
                    end=end,
                )
            else:
                batch = await asyncio.to_thread(
                    self.provider.get_historical_prices,
                    symbol,
                    exchange,
                    interval=interval,
                    start=start,
                    end=end,
                )
        except ProviderError as exc:
            logger.warning("market_data_collection_failed", symbol=symbol, error=str(exc))
            if self.repository is not None:
                await self.repository.log_collection(
                    provider=self.provider.name,
                    operation=operation,
                    status="failed",
                    stock_id=None,
                    fetched=0,
                    written=0,
                    started_at=started_at,
                    error_message=str(exc),
                    meta={"symbol": symbol, "exchange": exchange, "interval": interval},
                )
            raise

        if self.repository is None:
            return batch

        stock = await self.repository.upsert_stock_from_info(info)
        written = await self.repository.save_candles(stock.id, batch.candles)
        await self.repository.log_collection(
            provider=batch.provider,
            operation=operation,
            status=batch.quality_status,
            stock_id=stock.id,
            fetched=len(batch.candles) + batch.skipped_incomplete,
            written=written,
            started_at=started_at,
            meta={
                "interval": interval,
                "stale": batch.is_stale,
                "skipped_incomplete": batch.skipped_incomplete,
                "retrieved_at": batch.retrieved_at.isoformat(),
                "disclaimer": batch.disclaimer,
            },
        )
        return batch
