"""PostgreSQL persistence for collected market data."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ops import DataSourceLog
from app.models.price import IntradayPrice, StockPrice
from app.models.stock import Stock
from app.providers.persistence import should_overwrite, should_persist
from app.providers.types import NormalizedCandle, StockInfo, StockSearchHit

UTC = timezone.utc
DAILY_INTERVALS = {"1d", "1wk", "1mo"}


class MarketDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_stock(self, symbol: str, exchange: str) -> Stock | None:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        return result.scalar_one_or_none()

    async def upsert_stock_from_hit(self, hit: StockSearchHit) -> Stock:
        stock = await self.get_stock(hit.symbol, hit.exchange)
        if stock is None:
            stock = Stock(
                symbol=hit.symbol,
                exchange=hit.exchange,
                name=hit.name,
                sector=hit.sector,
                instrument_type=hit.instrument_type,
                provider_symbol=hit.provider_symbol,
            )
            self.session.add(stock)
            await self.session.flush()
            return stock

        stock.name = hit.name or stock.name
        stock.sector = hit.sector or stock.sector
        stock.provider_symbol = hit.provider_symbol
        stock.instrument_type = hit.instrument_type
        await self.session.flush()
        return stock

    async def upsert_stock_from_info(self, info: StockInfo) -> Stock:
        hit = StockSearchHit(
            symbol=info.symbol,
            exchange=info.exchange,
            name=info.name,
            provider_symbol=info.provider_symbol,
            instrument_type=info.instrument_type,
            sector=info.sector,
        )
        stock = await self.upsert_stock_from_hit(hit)
        stock.industry = info.industry or stock.industry
        await self.session.flush()
        return stock

    async def save_candles(self, stock_id: UUID, candles: list[NormalizedCandle]) -> int:
        written = 0
        for candle in candles:
            if not should_persist(candle):
                continue
            if candle.interval in DAILY_INTERVALS:
                written += await self._upsert_daily(stock_id, candle)
            else:
                written += await self._upsert_intraday(stock_id, candle)
        await self.session.flush()
        return written

    async def log_collection(
        self,
        *,
        provider: str,
        operation: str,
        status: str,
        stock_id: UUID | None,
        fetched: int,
        written: int,
        started_at: datetime,
        error_message: str | None = None,
        meta: dict | None = None,
    ) -> None:
        self.session.add(
            DataSourceLog(
                source_name=provider,
                operation=operation,
                status=status,
                stock_id=stock_id,
                records_fetched=fetched,
                records_written=written,
                started_at=started_at,
                finished_at=datetime.now(tz=UTC),
                error_message=error_message,
                request_meta=meta,
            )
        )
        await self.session.flush()

    async def _upsert_daily(self, stock_id: UUID, candle: NormalizedCandle) -> int:
        current = await self._get_daily(stock_id, candle)
        if current is not None and not should_overwrite(current.quality_status, candle):
            return 0

        values = {
            "stock_id": stock_id,
            "interval": candle.interval,
            "trade_date": candle.trade_date,
            "timestamp": candle.timestamp,
            "open": candle.open,
            "high": candle.high,
            "low": candle.low,
            "close": candle.close,
            "adjusted_close": candle.adjusted_close,
            "volume": candle.volume,
            "provider": candle.provider,
            "source_timestamp": candle.source_timestamp,
            "retrieved_at": candle.retrieved_at,
            "quality_status": candle.quality_status,
        }
        stmt = insert(StockPrice).values(**values)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_stock_prices_candle",
            set_={key: stmt.excluded[key] for key in values if key != "stock_id"},
        )
        await self.session.execute(stmt)
        return 1

    async def _upsert_intraday(self, stock_id: UUID, candle: NormalizedCandle) -> int:
        current = await self._get_intraday(stock_id, candle)
        if current is not None and not should_overwrite(current.quality_status, candle):
            return 0

        values = {
            "stock_id": stock_id,
            "interval": candle.interval,
            "trade_date": candle.trade_date,
            "timestamp": candle.timestamp,
            "open": candle.open,
            "high": candle.high,
            "low": candle.low,
            "close": candle.close,
            "volume": candle.volume,
            "provider": candle.provider,
            "source_timestamp": candle.source_timestamp,
            "retrieved_at": candle.retrieved_at,
            "quality_status": candle.quality_status,
        }
        stmt = insert(IntradayPrice).values(**values)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_intraday_prices_candle",
            set_={key: stmt.excluded[key] for key in values if key != "stock_id"},
        )
        await self.session.execute(stmt)
        return 1

    async def _get_daily(self, stock_id: UUID, candle: NormalizedCandle) -> StockPrice | None:
        result = await self.session.execute(
            select(StockPrice).where(
                StockPrice.stock_id == stock_id,
                StockPrice.interval == candle.interval,
                StockPrice.timestamp == candle.timestamp,
            )
        )
        return result.scalar_one_or_none()

    async def _get_intraday(self, stock_id: UUID, candle: NormalizedCandle) -> IntradayPrice | None:
        result = await self.session.execute(
            select(IntradayPrice).where(
                IntradayPrice.stock_id == stock_id,
                IntradayPrice.interval == candle.interval,
                IntradayPrice.timestamp == candle.timestamp,
            )
        )
        return result.scalar_one_or_none()
