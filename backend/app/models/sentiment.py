"""Sentiment scores for news, social posts, and stock-level aggregates."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.ml import ModelVersion
    from app.models.news import NewsArticle
    from app.models.social import SocialPost
    from app.models.stock import Stock


class SentimentAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sentiment_analysis"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('news', 'social', 'aggregate')",
            name="ck_sentiment_analysis_source_type",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_sentiment_analysis_confidence",
        ),
        Index("ix_sentiment_analysis_stock_id_analyzed_at", "stock_id", "analyzed_at"),
        Index("ix_sentiment_analysis_analyzed_at", "analyzed_at"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    news_article_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("news_articles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    social_post_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("social_posts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    score: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 5), nullable=True)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    stock: Mapped["Stock"] = relationship(back_populates="sentiment_scores")
    news_article: Mapped["NewsArticle | None"] = relationship(back_populates="sentiment_scores")
    social_post: Mapped["SocialPost | None"] = relationship(back_populates="sentiment_scores")
    model_version: Mapped["ModelVersion | None"] = relationship(back_populates="sentiment_scores")
