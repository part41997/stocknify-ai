"""Listed equity master record for NSE/BSE symbols."""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Date, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.financials import CompanyFundamental, FinancialResult, ShareholdingPattern
    from app.models.news import NewsArticle
    from app.models.prediction import Prediction
    from app.models.price import IntradayPrice, StockPrice
    from app.models.research import ResearchReport
    from app.models.sentiment import SentimentAnalysis
    from app.models.social import SocialPost
    from app.models.technical import TechnicalIndicator
    from app.models.watchlist import WatchlistItem


class Stock(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stocks"
    __table_args__ = (
        UniqueConstraint("exchange", "symbol", name="uq_stocks_exchange_symbol"),
        CheckConstraint("exchange IN ('NSE', 'BSE')", name="ck_stocks_exchange"),
        CheckConstraint("instrument_type IN ('equity', 'index')", name="ck_stocks_instrument_type"),
    )

    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    exchange: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    isin: Mapped[str | None] = mapped_column(String(12), unique=True, nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    face_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    listed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    instrument_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="equity",
        server_default="equity",
    )
    provider_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    prices: Mapped[list["StockPrice"]] = relationship(back_populates="stock", cascade="all, delete-orphan")
    intraday_prices: Mapped[list["IntradayPrice"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    financial_results: Mapped[list["FinancialResult"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    fundamentals: Mapped[list["CompanyFundamental"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    shareholding_patterns: Mapped[list["ShareholdingPattern"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    news_articles: Mapped[list["NewsArticle"]] = relationship(back_populates="stock")
    social_posts: Mapped[list["SocialPost"]] = relationship(back_populates="stock")
    sentiment_scores: Mapped[list["SentimentAnalysis"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    technical_indicators: Mapped[list["TechnicalIndicator"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    research_reports: Mapped[list["ResearchReport"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    predictions: Mapped[list["Prediction"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
    watchlist_items: Mapped[list["WatchlistItem"]] = relationship(
        back_populates="stock",
        cascade="all, delete-orphan",
    )
