"""Model versions and evaluation metrics."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.prediction import Prediction
    from app.models.sentiment import SentimentAnalysis


class ModelVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_model_versions_name_version"),
        CheckConstraint("horizon IN ('intraday', 'swing', 'sentiment')", name="ck_model_versions_horizon"),
        Index("ix_model_versions_name_is_active", "name", "is_active"),
    )

    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon: Mapped[str] = mapped_column(String(16), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False, default="xgboost", server_default="xgboost")
    artifact_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    hyperparameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    feature_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    metrics: Mapped[list["ModelMetric"]] = relationship(
        back_populates="model_version",
        cascade="all, delete-orphan",
    )
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="model_version")
    sentiment_scores: Mapped[list["SentimentAnalysis"]] = relationship(back_populates="model_version")


class ModelMetric(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_metrics"
    __table_args__ = (
        UniqueConstraint(
            "model_version_id",
            "metric_name",
            "dataset_split",
            name="uq_model_metrics_version_metric_split",
        ),
        Index("ix_model_metrics_evaluated_at", "evaluated_at"),
    )

    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_value: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    dataset_split: Mapped[str] = mapped_column(String(32), nullable=False, default="test", server_default="test")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    model_version: Mapped["ModelVersion"] = relationship(back_populates="metrics")
