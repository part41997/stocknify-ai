"""Computed technical indicator snapshots."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.stock import Stock


class TechnicalIndicator(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "technical_indicators"
    __table_args__ = (
        UniqueConstraint(
            "stock_id",
            "interval",
            "timestamp",
            "indicator_name",
            name="uq_technical_indicators_snapshot",
        ),
        Index("ix_technical_indicators_stock_id_trade_date", "stock_id", "trade_date"),
        Index("ix_technical_indicators_stock_id_timestamp", "stock_id", "timestamp"),
        Index("ix_technical_indicators_trade_date", "trade_date"),
        Index("ix_technical_indicators_timestamp", "timestamp"),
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
    indicator_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    indicator_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    values: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    stock: Mapped["Stock"] = relationship(back_populates="technical_indicators")
