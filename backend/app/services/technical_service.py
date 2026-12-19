"""Technical analysis service."""

from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError
from app.providers.registry import get_provider
from app.providers.types import NormalizedCandle
from app.schemas.common import CapabilityStatus
from app.services.collector import MarketDataCollector
from app.services.market_repository import MarketDataRepository
from app.technical.candles import MIN_CANDLES
from app.technical.engine import TechnicalAnalysisEngine
from app.technical.repository import TechnicalRepository

logger = get_logger(__name__)
SUPPORTED_INTERVALS = {"1d", "15m", "5m"}


class TechnicalService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        provider: MarketDataProvider | None = None,
        engine: TechnicalAnalysisEngine | None = None,
    ) -> None:
        self.session = session
        self.provider = provider or get_provider()
        self.engine = engine or TechnicalAnalysisEngine()

    async def get_indicators(
        self,
        symbol: str,
        *,
        interval: str = "1d",
        exchange: str = "NSE",
        as_of: datetime | None = None,
    ) -> dict:
        if interval not in SUPPORTED_INTERVALS:
            return {
                "symbol": symbol.upper(),
                "exchange": exchange.upper(),
                "interval": interval,
                "status": "unsupported_interval",
                "technical_score": None,
                "supporting_evidence": ["Supported intervals are 1d, 15m, and 5m."],
            }

        daily, daily_source = await self._load_candles(symbol, exchange, "1d")
        five, five_source = await self._load_candles(symbol, exchange, "5m")
        if interval == "1d":
            candles, source = daily, daily_source
        elif interval == "5m":
            candles, source = five, five_source
        else:
            candles, source = await self._load_candles(symbol, exchange, interval)

        report = self.engine.analyse(
            candles,
            symbol=symbol,
            interval=interval,
            exchange=exchange,
            as_of=as_of,
            daily_candles=daily,
            five_minute_candles=five,
        )
        report["candle_source"] = {
            "analysis": source,
            "daily": daily_source,
            "five_minute": five_source,
        }
        persisted = False
        if self.session is not None:
            persisted = await self._persist(symbol, exchange, report)
        report["persisted"] = persisted
        return report

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="technical_analysis",
            status="ready",
            message=(
                "Calculates RSI, MACD, EMA, SMA, session VWAP, ATR, volume, support/resistance, "
                "momentum, crossovers, and a 0-100 technical score from complete OHLCV candles. "
                "Insufficient history is reported and missing values stay blank."
            ),
        )

    async def _load_candles(self, symbol: str, exchange: str, interval: str) -> tuple[list[dict], dict]:
        stored: list[dict] = []
        if self.session is not None:
            try:
                repository = TechnicalRepository(self.session)
                stock = await MarketDataRepository(self.session).get_stock(symbol, exchange)
                if stock is not None:
                    stored = (
                        await repository.load_daily(stock.id)
                        if interval == "1d"
                        else await repository.load_intraday(stock.id, interval)
                    )
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("technical_db_read_failed", error=str(exc), interval=interval)
                await self.session.rollback()
                stored = []
        if len(stored) >= MIN_CANDLES.get(interval, 50):
            return stored, {"status": "ok", "origin": "database", "candles": len(stored)}

        fetched, fetch_status = await self._fetch_provider(symbol, exchange, interval)
        if fetched:
            return fetched, {"status": fetch_status, "origin": "provider", "candles": len(fetched)}
        if stored:
            return stored, {"status": "partial", "origin": "database", "candles": len(stored)}
        return [], {"status": fetch_status, "origin": "provider", "candles": 0}

    async def _fetch_provider(self, symbol: str, exchange: str, interval: str) -> tuple[list[dict], str]:
        persist = self.session is not None
        repository = MarketDataRepository(self.session) if persist and self.session is not None else None
        collector = MarketDataCollector(self.provider, repository)
        try:
            if interval == "1d":
                batch = await collector.collect_historical_prices(symbol, exchange, interval="1d")
            else:
                batch = await collector.collect_intraday_prices(symbol, exchange, interval=interval)
            if persist and self.session is not None:
                await self.session.commit()
            candles = [_from_normalized(candle) for candle in batch.candles]
            return candles, "ok" if candles else "unavailable"
        except ProviderError as exc:
            logger.warning("technical_provider_failed", error=str(exc), interval=interval)
            if self.session is not None:
                await self.session.rollback()
            return [], "unavailable"
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("technical_provider_persist_failed", error=str(exc), interval=interval)
            if self.session is not None:
                await self.session.rollback()
            try:
                collector = MarketDataCollector(self.provider, None)
                if interval == "1d":
                    batch = await collector.collect_historical_prices(symbol, exchange, interval="1d")
                else:
                    batch = await collector.collect_intraday_prices(symbol, exchange, interval=interval)
                candles = [_from_normalized(candle) for candle in batch.candles]
                return candles, "ok" if candles else "unavailable"
            except ProviderError:
                return [], "unavailable"

    async def _persist(self, symbol: str, exchange: str, report: dict) -> bool:
        if self.session is None:
            return False
        repository = TechnicalRepository(self.session)
        try:
            stock = await repository.get_or_create_stock(symbol, exchange)
            written = await repository.save_analysis(stock.id, report)
            await repository.log_collection(
                status="complete" if report.get("status") == "ok" else "partial",
                stock_id=stock.id,
                fetched=int((report.get("history") or {}).get("available_candles") or 0),
                written=written,
                error_message=None if report.get("status") == "ok" else report.get("status"),
                meta={"interval": report.get("interval"), "score": report.get("technical_score")},
            )
            await self.session.commit()
            return written > 0
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("technical_persist_failed", error=str(exc))
            await self.session.rollback()
            return False


def _from_normalized(candle: NormalizedCandle) -> dict:
    return {
        "timestamp": candle.timestamp,
        "open": float(candle.open),
        "high": float(candle.high),
        "low": float(candle.low),
        "close": float(candle.close),
        "volume": float(candle.volume),
    }
