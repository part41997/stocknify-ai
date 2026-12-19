"""Historical prices, intraday collection, and index downloads."""

import asyncio
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.models.price import StockPrice
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError
from app.providers.registry import get_provider
from app.providers.types import YAHOO_DISCLAIMER, CandleBatch
from app.schemas.common import CapabilityStatus
from app.schemas.stock import HistoricalBar
from app.services.collector import MarketDataCollector
from app.services.market_repository import MarketDataRepository
from app.services.market_status import market_status

logger = get_logger(__name__)


class MarketService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        provider: MarketDataProvider | None = None,
    ) -> None:
        self.session = session
        self.provider = provider or get_provider()

    def _collector(self, *, persist: bool = True) -> MarketDataCollector:
        repository = (
            MarketDataRepository(self.session) if persist and self.session is not None else None
        )
        return MarketDataCollector(self.provider, repository)

    async def get_history(self, symbol: str, exchange: str = "NSE") -> list[HistoricalBar]:
        if self.session is not None:
            try:
                stored = await self._load_daily(symbol, exchange)
                if stored:
                    return stored
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("history_db_read_failed", error=str(exc))
                await self.session.rollback()
        try:
            batch = await self._collect_history_batch(symbol, exchange, interval="1d", persist=True)
        except ProviderError:
            return []
        except AppError:
            try:
                batch = await self._collect_history_batch(symbol, exchange, interval="1d", persist=False)
            except ProviderError:
                return []
        return [
            self._to_bar(candle.timestamp, candle.open, candle.high, candle.low, candle.close, candle.volume)
            for candle in batch.candles
        ]

    async def collect_history(self, symbol: str, exchange: str = "NSE", interval: str = "1d") -> dict:
        batch = await self._collect_history_batch(symbol, exchange, interval=interval, persist=True)
        return self._batch_payload(batch)

    async def collect_intraday(self, symbol: str, exchange: str = "NSE", interval: str = "5m") -> dict:
        batch = await self._collect_intraday_batch(symbol, exchange, interval=interval, persist=True)
        return self._batch_payload(batch)

    async def collect_indices(self, interval: str = "1d") -> dict:
        try:
            batches = await self._collector(persist=True).collect_market_indices(interval=interval)
            await self._commit_required()
        except (SQLAlchemyError, OSError) as exc:
            await self._rollback()
            raise AppError(
                "PostgreSQL is required to persist collected market data.",
                status_code=503,
                code="database_unavailable",
            ) from exc
        return {
            "disclaimer": YAHOO_DISCLAIMER,
            "indices": {code: self._batch_payload(batch) for code, batch in batches.items()},
        }

    async def get_overview(self) -> dict:
        nifty = await self.get_index_quote("NIFTY50")
        bank = await self.get_index_quote("NIFTYBANK")
        return {
            "market_status": market_status(),
            "nifty50": nifty,
            "banknifty": bank,
            "disclaimer": YAHOO_DISCLAIMER,
        }

    async def get_index_quote(self, code: str) -> dict:
        history = await self.get_history(code, "NSE")
        return self._quote_from_history(code, "NSE", history, name=code)

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> dict:
        history = await self.get_history(symbol, exchange)
        quote = self._quote_from_history(symbol, exchange, history)
        try:
            snapshot = await self.get_intraday_snapshot(symbol, exchange)
            latest = snapshot.get("latest") or {}
            if latest.get("close") is not None:
                quote["last_price"] = float(latest["close"])
                quote["last_timestamp"] = latest.get("timestamp")
                quote["intraday_quality"] = snapshot.get("quality_status")
                quote["intraday_stale"] = snapshot.get("is_stale")
        except (ProviderError, AppError, TypeError, ValueError):
            pass
        try:
            info = await asyncio.to_thread(self.provider.get_stock_info, symbol, exchange)
            quote["name"] = info.name
            quote["sector"] = info.sector
            quote["industry"] = info.industry
            quote["currency"] = info.currency
            quote["provider_symbol"] = info.provider_symbol
        except ProviderError as exc:
            quote["profile_error"] = str(exc)
        return quote

    async def get_intraday_snapshot(self, symbol: str, exchange: str = "NSE") -> dict:
        try:
            payload = await self.collect_intraday(symbol, exchange, interval="5m")
        except AppError:
            try:
                batch = await self._collect_intraday_batch(symbol, exchange, interval="5m", persist=False)
                payload = self._batch_payload(batch)
            except ProviderError as exc:
                return self._failed_snapshot(symbol, exchange, str(exc))
        except ProviderError as exc:
            return self._failed_snapshot(symbol, exchange, str(exc))
        latest = payload["candles"][-1] if payload["candles"] else None
        return {
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "interval": "5m",
            "latest": latest,
            "quality_status": payload["quality_status"],
            "is_stale": payload["is_stale"],
            "disclaimer": YAHOO_DISCLAIMER,
        }

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="market_data",
            status="ready",
            message=YAHOO_DISCLAIMER,
        )

    async def _collect_history_batch(
        self,
        symbol: str,
        exchange: str,
        *,
        interval: str,
        persist: bool,
    ) -> CandleBatch:
        try:
            batch = await self._collector(persist=persist).collect_historical_prices(
                symbol,
                exchange,
                interval=interval,
            )
            if persist:
                await self._commit_required()
            return batch
        except (SQLAlchemyError, OSError) as exc:
            await self._rollback()
            if persist:
                raise AppError(
                    "PostgreSQL is required to persist collected market data.",
                    status_code=503,
                    code="database_unavailable",
                ) from exc
            raise

    async def _collect_intraday_batch(
        self,
        symbol: str,
        exchange: str,
        *,
        interval: str,
        persist: bool,
    ) -> CandleBatch:
        try:
            batch = await self._collector(persist=persist).collect_intraday_prices(
                symbol,
                exchange,
                interval=interval,
            )
            if persist:
                await self._commit_required()
            return batch
        except (SQLAlchemyError, OSError) as exc:
            await self._rollback()
            if persist:
                raise AppError(
                    "PostgreSQL is required to persist collected market data.",
                    status_code=503,
                    code="database_unavailable",
                ) from exc
            raise

    async def _commit_required(self) -> None:
        if self.session is None:
            raise AppError(
                "PostgreSQL is required to persist collected market data.",
                status_code=503,
                code="database_unavailable",
            )
        await self.session.commit()

    async def _rollback(self) -> None:
        if self.session is not None:
            await self.session.rollback()

    async def _load_daily(self, symbol: str, exchange: str) -> list[HistoricalBar]:
        if self.session is None:
            return []
        repository = MarketDataRepository(self.session)
        stock = await repository.get_stock(symbol, exchange)
        if stock is None:
            return []
        result = await self.session.execute(
            select(StockPrice)
            .where(StockPrice.stock_id == stock.id, StockPrice.interval == "1d")
            .order_by(StockPrice.timestamp.asc())
        )
        rows = result.scalars().all()
        return [
            self._to_bar(row.timestamp, row.open, row.high, row.low, row.close, row.volume)
            for row in rows
        ]

    def _batch_payload(self, batch: CandleBatch) -> dict:
        return {
            "provider": batch.provider,
            "retrieved_at": batch.retrieved_at.isoformat(),
            "quality_status": batch.quality_status,
            "is_stale": batch.is_stale,
            "skipped_incomplete": batch.skipped_incomplete,
            "disclaimer": batch.disclaimer,
            "notes": batch.notes,
            "candles": [
                {
                    "timestamp": candle.timestamp.isoformat(),
                    "source_timestamp": candle.source_timestamp.isoformat(),
                    "open": str(candle.open),
                    "high": str(candle.high),
                    "low": str(candle.low),
                    "close": str(candle.close),
                    "volume": candle.volume,
                    "quality_status": candle.quality_status,
                    "provider": candle.provider,
                    "retrieved_at": candle.retrieved_at.isoformat(),
                }
                for candle in batch.candles
            ],
        }

    @staticmethod
    def _failed_snapshot(symbol: str, exchange: str, error: str) -> dict:
        return {
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "status": "failed",
            "error": error,
            "disclaimer": YAHOO_DISCLAIMER,
        }

    @staticmethod
    def _quote_from_history(
        symbol: str,
        exchange: str,
        history: list[HistoricalBar],
        *,
        name: str | None = None,
    ) -> dict:
        if not history:
            return {
                "symbol": symbol.upper(),
                "exchange": exchange.upper(),
                "name": name,
                "status": "unavailable",
                "last_price": None,
                "change": None,
                "change_pct": None,
                "disclaimer": YAHOO_DISCLAIMER,
            }
        latest = history[-1]
        previous = history[-2] if len(history) > 1 else None
        last_price = float(latest.close)
        prev_close = float(previous.close) if previous is not None else None
        change = None if prev_close in (None, 0) else last_price - prev_close
        change_pct = None if prev_close in (None, 0) or change is None else change / prev_close
        return {
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "name": name,
            "status": "ok",
            "last_price": last_price,
            "previous_close": prev_close,
            "change": change,
            "change_pct": change_pct,
            "open": float(latest.open),
            "high": float(latest.high),
            "low": float(latest.low),
            "volume": float(latest.volume),
            "last_timestamp": latest.timestamp.isoformat(),
            "bars": len(history),
            "disclaimer": YAHOO_DISCLAIMER,
        }

    @staticmethod
    def _to_bar(
        timestamp: datetime,
        open_: Decimal,
        high: Decimal,
        low: Decimal,
        close: Decimal,
        volume: int | Decimal,
    ) -> HistoricalBar:
        return HistoricalBar(
            timestamp=timestamp,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=Decimal(volume),
        )
