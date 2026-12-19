"""Daily and intraday OHLCV candle records."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import BigSerialPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.stock import Stock


class StockPrice(BigSerialPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_prices"
    __table_args__ = (
        UniqueConstraint("stock_id", "interval", "timestamp", name="uq_stock_prices_candle"),
        CheckConstraint("interval IN ('1d', '1wk', '1mo')", name="ck_stock_prices_interval"),
        CheckConstraint(
            "quality_status IN ('complete', 'incomplete', 'stale', 'partial')",
            name="ck_stock_prices_quality_status",
        ),
        Index("ix_stock_prices_stock_id_trade_date", "stock_id", "trade_date"),
        Index("ix_stock_prices_stock_id_timestamp", "stock_id", "timestamp"),
        Index("ix_stock_prices_trade_date", "trade_date"),
        Index("ix_stock_prices_timestamp", "timestamp"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    interval: Mapped[str] = mapped_column(String(8), nullable=False, default="1d", server_default="1d")
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    adjusted_close: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown", server_default="unknown")
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    quality_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="complete",
        server_default="complete",
    )

    stock: Mapped["Stock"] = relationship(back_populates="prices")


class IntradayPrice(BigSerialPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "intraday_prices"
    __table_args__ = (
        UniqueConstraint("stock_id", "interval", "timestamp", name="uq_intraday_prices_candle"),
        CheckConstraint("interval IN ('1m', '5m', '15m', '30m', '1h')", name="ck_intraday_prices_interval"),
        CheckConstraint(
            "quality_status IN ('complete', 'incomplete', 'stale', 'partial')",
            name="ck_intraday_prices_quality_status",
        ),
        Index("ix_intraday_prices_stock_id_trade_date", "stock_id", "trade_date"),
        Index("ix_intraday_prices_stock_id_timestamp", "stock_id", "timestamp"),
        Index("ix_intraday_prices_trade_date", "trade_date"),
        Index("ix_intraday_prices_timestamp", "timestamp"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    interval: Mapped[str] = mapped_column(String(8), nullable=False, default="1m", server_default="1m")
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown", server_default="unknown")
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    quality_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="complete",
        server_default="complete",
    )

    stock: Mapped["Stock"] = relationship(back_populates="intraday_prices")
