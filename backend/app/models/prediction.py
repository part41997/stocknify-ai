"""Predictions, feature snapshots, and realized outcomes."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.ml import ModelVersion
    from app.models.stock import Stock


class Prediction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("horizon IN ('intraday', 'swing')", name="ck_predictions_horizon"),
        CheckConstraint(
            "probability_up IS NULL OR (probability_up >= 0 AND probability_up <= 1)",
            name="ck_predictions_probability_up",
        ),
        CheckConstraint(
            "probability_down IS NULL OR (probability_down >= 0 AND probability_down <= 1)",
            name="ck_predictions_probability_down",
        ),
        CheckConstraint(
            "probability_flat IS NULL OR (probability_flat >= 0 AND probability_flat <= 1)",
            name="ck_predictions_probability_flat",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_predictions_confidence",
        ),
        Index("ix_predictions_stock_id_predicted_at", "stock_id", "predicted_at"),
        Index("ix_predictions_predicted_at", "predicted_at"),
        Index("ix_predictions_target_at", "target_at"),
    )

    stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stocks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    horizon: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    predicted_return: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    probability_up: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    probability_down: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    probability_flat: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", server_default="open")

    stock: Mapped["Stock"] = relationship(back_populates="predictions")
    model_version: Mapped["ModelVersion"] = relationship(back_populates="predictions")
    features: Mapped["PredictionFeature | None"] = relationship(
        back_populates="prediction",
        cascade="all, delete-orphan",
        uselist=False,
    )
    outcome: Mapped["PredictionOutcome | None"] = relationship(
        back_populates="prediction",
        cascade="all, delete-orphan",
        uselist=False,
    )


class PredictionFeature(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prediction_features"

    prediction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("predictions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    prediction: Mapped["Prediction"] = relationship(back_populates="features")


class PredictionOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prediction_outcomes"
    __table_args__ = (Index("ix_prediction_outcomes_evaluated_at", "evaluated_at"),)

    prediction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("predictions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    realized_return: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    realized_direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    was_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    prediction: Mapped["Prediction"] = relationship(back_populates="outcome")
