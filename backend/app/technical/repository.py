"""Persist technical indicator snapshots in PostgreSQL."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ops import DataSourceLog
from app.models.price import IntradayPrice, StockPrice
from app.models.stock import Stock
from app.models.technical import TechnicalIndicator

UTC = timezone.utc
SNAPSHOT_FIELDS = (
    "rsi_14",
    "macd",
    "macd_signal",
    "macd_hist",
    "ema_9",
    "ema_20",
    "ema_50",
    "sma_50",
    "sma_200",
    "vwap",
    "atr_14",
    "volume_ma",
    "relative_volume",
    "technical_score",
)


class TechnicalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_stock(self, symbol: str, exchange: str) -> Stock:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is not None:
            return stock
        stock = Stock(symbol=symbol.upper(), exchange=exchange.upper(), name=symbol.upper())
        self.session.add(stock)
        await self.session.flush()
        return stock

    async def load_daily(self, stock_id: UUID) -> list[dict]:
        result = await self.session.execute(
            select(StockPrice)
            .where(
                StockPrice.stock_id == stock_id,
                StockPrice.interval == "1d",
                StockPrice.quality_status == "complete",
            )
            .order_by(StockPrice.timestamp.asc())
        )
        return [_daily_row(row) for row in result.scalars().all()]

    async def load_intraday(self, stock_id: UUID, interval: str) -> list[dict]:
        result = await self.session.execute(
            select(IntradayPrice)
            .where(
                IntradayPrice.stock_id == stock_id,
                IntradayPrice.interval == interval,
                IntradayPrice.quality_status == "complete",
            )
            .order_by(IntradayPrice.timestamp.asc())
        )
        return [_intraday_row(row) for row in result.scalars().all()]

    async def save_analysis(self, stock_id: UUID, report: dict) -> int:
        if report.get("status") != "ok" or not report.get("as_of"):
            return 0
        timestamp = datetime.fromisoformat(report["as_of"])
        trade_date = timestamp.date()
        written = 0
        indicators = report.get("indicators") or {}
        values = {
            "rsi_14": indicators.get("rsi_14"),
            "macd": indicators.get("macd"),
            "macd_signal": indicators.get("macd_signal"),
            "macd_hist": indicators.get("macd_hist"),
            "ema_9": indicators.get("ema_9"),
            "ema_20": indicators.get("ema_20"),
            "ema_50": indicators.get("ema_50"),
            "sma_50": indicators.get("sma_50"),
            "sma_200": indicators.get("sma_200"),
            "vwap": indicators.get("vwap"),
            "atr_14": indicators.get("atr_14"),
            "volume_ma": indicators.get("volume_ma"),
            "relative_volume": indicators.get("relative_volume"),
            "technical_score": report.get("technical_score"),
        }
        for name in SNAPSHOT_FIELDS:
            await self._upsert(
                stock_id=stock_id,
                interval=report["interval"],
                timestamp=timestamp,
                trade_date=trade_date,
                indicator_name=name,
                indicator_value=values.get(name),
                parameters={"interval": report["interval"]},
                values={"value": values.get(name)},
            )
            written += 1
        await self._upsert(
            stock_id=stock_id,
            interval=report["interval"],
            timestamp=timestamp,
            trade_date=trade_date,
            indicator_name="technical_snapshot",
            indicator_value=report.get("technical_score"),
            parameters={"interval": report["interval"]},
            values=report,
        )
        written += 1
        await self.session.flush()
        return written

    async def log_collection(
        self,
        *,
        status: str,
        stock_id: UUID | None,
        fetched: int,
        written: int,
        error_message: str | None = None,
        meta: dict | None = None,
    ) -> None:
        now = datetime.now(tz=UTC)
        self.session.add(
            DataSourceLog(
                source_name="technical_engine",
                operation="technical_analysis",
                status=status,
                stock_id=stock_id,
                records_fetched=fetched,
                records_written=written,
                started_at=now,
                finished_at=now,
                error_message=error_message,
                request_meta=meta,
            )
        )
        await self.session.flush()

    async def _upsert(
        self,
        *,
        stock_id: UUID,
        interval: str,
        timestamp: datetime,
        trade_date,
        indicator_name: str,
        indicator_value: float | int | None,
        parameters: dict,
        values: dict,
    ) -> None:
        result = await self.session.execute(
            select(TechnicalIndicator).where(
                TechnicalIndicator.stock_id == stock_id,
                TechnicalIndicator.interval == interval,
                TechnicalIndicator.timestamp == timestamp,
                TechnicalIndicator.indicator_name == indicator_name,
            )
        )
        row = result.scalar_one_or_none()
        numeric = None if indicator_value is None else Decimal(str(round(float(indicator_value), 6)))
        if row is None:
            self.session.add(
                TechnicalIndicator(
                    stock_id=stock_id,
                    interval=interval,
                    trade_date=trade_date,
                    timestamp=timestamp,
                    indicator_name=indicator_name,
                    indicator_value=numeric,
                    parameters=parameters,
                    values=values,
                )
            )
            return
        row.indicator_value = numeric
        row.parameters = parameters
        row.values = values
        row.trade_date = trade_date


def _daily_row(row: StockPrice) -> dict:
    return {
        "timestamp": row.timestamp,
        "open": float(row.open),
        "high": float(row.high),
        "low": float(row.low),
        "close": float(row.close),
        "volume": float(row.volume) if row.volume is not None else None,
    }


def _intraday_row(row: IntradayPrice) -> dict:
    return {
        "timestamp": row.timestamp,
        "open": float(row.open),
        "high": float(row.high),
        "low": float(row.low),
        "close": float(row.close),
        "volume": float(row.volume) if row.volume is not None else None,
    }
