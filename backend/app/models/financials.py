"""Financial statements, fundamentals, and shareholding patterns."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.stock import Stock


class FinancialResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "financial_results"
    __table_args__ = (
        UniqueConstraint(
            "stock_id",
            "period_end",
            "period_type",
            "statement_type",
            "version",
            name="uq_financial_results_version",
        ),
        CheckConstraint("period_type IN ('quarterly', 'annual', 'ttm')", name="ck_financial_results_period_type"),
        CheckConstraint(
            "statement_type IN ('standalone', 'consolidated')",
            name="ck_financial_results_statement_type",
        ),
        CheckConstraint("version >= 1", name="ck_financial_results_version"),
        Index("ix_financial_results_stock_id_period_end", "stock_id", "period_end"),
        Index(
            "uq_financial_results_latest",
            "stock_id",
            "period_end",
            "period_type",
            "statement_type",
            unique=True,
            postgresql_where=text("is_latest IS TRUE"),
        ),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_end: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_quarter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    statement_type: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR", server_default="INR")
    revenue: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    operating_profit: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    net_income: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    eps: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    ebitda: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    operating_margin: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    net_profit_margin: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    total_assets: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    total_liabilities: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    total_debt: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    cash_flow: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    roe: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    roce: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    filed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    stock: Mapped["Stock"] = relationship(back_populates="financial_results")


class CompanyFundamental(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "company_fundamentals"
    __table_args__ = (
        UniqueConstraint(
            "stock_id",
            "as_of_date",
            "statement_type",
            name="uq_company_fundamentals_snapshot",
        ),
        CheckConstraint(
            "statement_type IN ('standalone', 'consolidated')",
            name="ck_company_fundamentals_statement_type",
        ),
        Index("ix_company_fundamentals_stock_id_as_of_date", "stock_id", "as_of_date"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    statement_type: Mapped[str] = mapped_column(String(16), nullable=False, default="consolidated")
    market_cap: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    pe_ratio: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    pb_ratio: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    roe: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    roce: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    debt_to_equity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    dividend_yield: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    book_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    eps_ttm: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    extras: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    stock: Mapped["Stock"] = relationship(back_populates="fundamentals")


class ShareholdingPattern(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "shareholding_patterns"
    __table_args__ = (
        UniqueConstraint("stock_id", "as_of_date", name="uq_shareholding_patterns_period"),
        Index("ix_shareholding_patterns_stock_id_as_of_date", "stock_id", "as_of_date"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    promoter_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    fii_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    dii_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    public_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    government_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    others_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    pledged_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    stock: Mapped["Stock"] = relationship(back_populates="shareholding_patterns")
