"""Resolve a listing, inspect stored candles, and fetch missing market data."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.price import StockPrice
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError, ProviderNotFoundError
from app.providers.quality import is_stale
from app.providers.types import StockSearchHit
from app.services.collector import MarketDataCollector
from app.services.market_repository import MarketDataRepository

logger = get_logger(__name__)
UTC = timezone.utc


class StockResearchAgent:
    def __init__(
        self,
        provider: MarketDataProvider,
        session: AsyncSession | None = None,
        *,
        daily_stale_days: int = 4,
    ) -> None:
        self.provider = provider
        self.session = session
        self.daily_stale_days = daily_stale_days

    async def resolve(self, query: str, exchange: str = "NSE") -> dict[str, Any]:
        ticker = query.strip()
        if not ticker:
            return {"status": "failed", "reason": "empty_query", "detail": "A stock symbol or name is required"}
        try:
            info = await asyncio.to_thread(self.provider.get_stock_info, ticker, exchange)
            return {
                "status": "ok",
                "symbol": info.symbol,
                "exchange": info.exchange or exchange.upper(),
                "name": info.name,
                "sector": info.sector,
                "industry": info.industry,
                "provider_symbol": info.provider_symbol,
                "source": "provider_info",
            }
        except (ProviderError, ProviderNotFoundError):
            pass
        try:
            hits = await asyncio.to_thread(self.provider.search_stock, ticker, exchange)
        except ProviderError as exc:
            return {"status": "failed", "reason": "unresolved_symbol", "detail": str(exc)}
        if not hits:
            return {
                "status": "failed",
                "reason": "unresolved_symbol",
                "detail": f"Unable to resolve {ticker} on {exchange.upper()}",
            }
        hit = _best_hit(hits, ticker, exchange)
        return {
            "status": "ok",
            "symbol": hit.symbol,
            "exchange": hit.exchange,
            "name": hit.name,
            "sector": hit.sector,
            "industry": None,
            "provider_symbol": hit.provider_symbol,
            "source": "provider_search",
        }

    async def check_existing(self, symbol: str, exchange: str) -> dict[str, Any]:
        snapshot = {
            "status": "partial" if self.session is None else "ok",
            "database": "unavailable" if self.session is None else "ok",
            "daily_candles": 0,
            "latest_daily_at": None,
            "daily_stale": True,
            "missing_daily": True,
        }
        if self.session is None:
            return snapshot
        try:
            repository = MarketDataRepository(self.session)
            stock = await repository.get_stock(symbol, exchange)
            if stock is None:
                snapshot["database"] = "ok"
                return snapshot
            count_result = await self.session.execute(
                select(func.count()).select_from(StockPrice).where(
                    StockPrice.stock_id == stock.id,
                    StockPrice.interval == "1d",
                )
            )
            latest_result = await self.session.execute(
                select(StockPrice.timestamp)
                .where(StockPrice.stock_id == stock.id, StockPrice.interval == "1d")
                .order_by(StockPrice.timestamp.desc())
                .limit(1)
            )
            count = int(count_result.scalar_one() or 0)
            latest = latest_result.scalar_one_or_none()
            snapshot.update(
                {
                    "database": "ok",
                    "stock_id": str(stock.id),
                    "daily_candles": count,
                    "latest_daily_at": latest.isoformat() if latest is not None else None,
                    "missing_daily": count == 0,
                    "daily_stale": True
                    if latest is None
                    else _timestamp_stale(latest, daily_stale_days=self.daily_stale_days),
                }
            )
            return snapshot
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("research_existing_data_check_failed", error=str(exc))
            if self.session is not None:
                await self.session.rollback()
            snapshot["status"] = "partial"
            snapshot["database"] = "unavailable"
            snapshot["detail"] = str(exc)
            return snapshot

    async def fetch_missing(self, symbol: str, exchange: str, existing: dict[str, Any]) -> dict[str, Any]:
        needs_fetch = bool(existing.get("missing_daily") or existing.get("daily_stale") or existing.get("database") != "ok")
        if not needs_fetch:
            return {
                "status": "ok",
                "action": "reused_stored_history",
                "daily_candles": existing.get("daily_candles"),
                "latest_daily_at": existing.get("latest_daily_at"),
                "persisted": True,
            }
        persist = self.session is not None and existing.get("database") == "ok"
        repository = MarketDataRepository(self.session) if persist and self.session is not None else None
        collector = MarketDataCollector(self.provider, repository)
        try:
            daily = await collector.collect_historical_prices(symbol, exchange, interval="1d")
            try:
                intraday = await collector.collect_intraday_prices(symbol, exchange, interval="5m")
                intraday_count = len(intraday.candles)
            except ProviderError as exc:
                logger.warning("research_intraday_fetch_failed", error=str(exc))
                intraday_count = 0
            if persist and self.session is not None:
                await self.session.commit()
            latest = max((candle.timestamp for candle in daily.candles), default=None)
            return {
                "status": "ok" if daily.candles else "unavailable",
                "action": "fetched_missing_history",
                "daily_candles": len(daily.candles),
                "intraday_candles": intraday_count,
                "latest_daily_at": latest.isoformat() if latest is not None else None,
                "daily_stale": _timestamp_stale(latest, daily_stale_days=self.daily_stale_days) if latest else True,
                "missing_daily": not daily.candles,
                "quality_status": daily.quality_status,
                "persisted": persist,
                "provider": daily.provider,
            }
        except ProviderError as exc:
            if self.session is not None:
                await self.session.rollback()
            return {"status": "unavailable", "action": "fetch_failed", "detail": str(exc), "daily_candles": 0}
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("research_market_persist_failed", error=str(exc))
            if self.session is not None:
                await self.session.rollback()
            collector = MarketDataCollector(self.provider, None)
            try:
                daily = await collector.collect_historical_prices(symbol, exchange, interval="1d")
            except ProviderError as provider_exc:
                return {
                    "status": "unavailable",
                    "action": "fetch_failed",
                    "detail": str(provider_exc),
                    "daily_candles": 0,
                }
            latest = max((candle.timestamp for candle in daily.candles), default=None)
            return {
                "status": "ok" if daily.candles else "unavailable",
                "action": "fetched_without_persist",
                "daily_candles": len(daily.candles),
                "latest_daily_at": latest.isoformat() if latest is not None else None,
                "daily_stale": _timestamp_stale(latest, daily_stale_days=self.daily_stale_days) if latest else True,
                "missing_daily": not daily.candles,
                "persisted": False,
                "detail": str(exc),
            }


def _best_hit(hits: list[StockSearchHit], query: str, exchange: str) -> StockSearchHit:
    wanted = query.strip().upper()
    for hit in hits:
        if hit.symbol.upper() == wanted and hit.exchange.upper() == exchange.upper():
            return hit
    for hit in hits:
        if hit.symbol.upper() == wanted:
            return hit
    return hits[0]


def _timestamp_stale(timestamp: datetime, *, daily_stale_days: int) -> bool:
    class _Candle:
        def __init__(self, value: datetime) -> None:
            self.timestamp = value if value.tzinfo else value.replace(tzinfo=UTC)

    return is_stale([_Candle(timestamp)], interval="1d", daily_stale_days=daily_stale_days)  # type: ignore[arg-type]
