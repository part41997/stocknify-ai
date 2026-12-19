"""Persist model versions, metrics, predictions, and feature snapshots."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.financials import FinancialResult
from app.models.ml import ModelMetric, ModelVersion
from app.models.news import NewsArticle
from app.models.prediction import Prediction, PredictionFeature
from app.models.sentiment import SentimentAnalysis
from app.models.stock import Stock

UTC = timezone.utc


class PredictionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_stock(self, symbol: str, exchange: str, sector: str | None = None) -> Stock:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is None:
            stock = Stock(symbol=symbol.upper(), exchange=exchange.upper(), name=symbol.upper(), sector=sector)
            self.session.add(stock)
            await self.session.flush()
            return stock
        if sector and not stock.sector:
            stock.sector = sector
        return stock

    async def load_fundamentals(self, stock_id: UUID) -> list[dict]:
        result = await self.session.execute(
            select(FinancialResult)
            .where(FinancialResult.stock_id == stock_id, FinancialResult.is_latest.is_(True))
            .order_by(FinancialResult.period_end.asc())
        )
        rows = []
        for row in result.scalars().all():
            rows.append(
                {
                    "period_end": row.period_end,
                    "publication_date": row.publication_date or row.period_end,
                    "revenue": float(row.revenue) if row.revenue is not None else None,
                    "net_income": float(row.net_income) if row.net_income is not None else None,
                }
            )
        return rows

    async def load_sentiment_series(self, stock_id: UUID, source_type: str) -> dict:
        result = await self.session.execute(
            select(SentimentAnalysis)
            .where(SentimentAnalysis.stock_id == stock_id, SentimentAnalysis.source_type == source_type)
            .order_by(SentimentAnalysis.analyzed_at.asc())
        )
        series = {}
        for row in result.scalars().all():
            series[row.analyzed_at.date()] = float(row.score)
        return series

    async def load_event_series(self, stock_id: UUID) -> dict:
        result = await self.session.execute(
            select(NewsArticle).where(NewsArticle.stock_id == stock_id).order_by(NewsArticle.published_at.asc())
        )
        series = {}
        for row in result.scalars().all():
            if row.published_at is None:
                continue
            events = (row.raw_payload or {}).get("events") or []
            series[row.published_at.date()] = 1.0 if events else 0.0
        return series

    async def save_model_version(self, metadata: dict) -> ModelVersion:
        result = await self.session.execute(
            select(ModelVersion).where(
                ModelVersion.name == metadata["model_name"],
                ModelVersion.version == metadata["version"],
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            row = ModelVersion(
                name=metadata["model_name"],
                version=metadata["version"],
                horizon=metadata["horizon"],
                algorithm="xgboost",
            )
            self.session.add(row)
        row.artifact_path = metadata.get("artifact_path")
        row.hyperparameters = metadata.get("hyperparameters")
        row.feature_schema = {
            "fields": metadata.get("feature_schema"),
            "importance": metadata.get("feature_importance"),
        }
        row.trained_at = datetime.fromisoformat(metadata["trained_at"])
        row.is_active = True
        await self.session.flush()
        await self._deactivate_others(row)
        await self._save_metrics(row.id, metadata)
        return row

    async def save_prediction(
        self,
        *,
        stock_id: UUID,
        model_version_id: UUID,
        horizon: str,
        payload: dict,
    ) -> Prediction:
        now = datetime.now(tz=UTC)
        target_at = now + (timedelta(hours=6) if horizon == "intraday" else timedelta(days=7))
        prediction = Prediction(
            stock_id=stock_id,
            model_version_id=model_version_id,
            horizon=horizon,
            predicted_at=now,
            target_at=target_at,
            direction=payload.get("direction"),
            probability_up=_decimal(payload.get("up_probability")),
            probability_down=_decimal(payload.get("down_probability")),
            probability_flat=_decimal(payload.get("neutral_probability")),
            confidence=_decimal(
                max(
                    payload.get("up_probability") or 0,
                    payload.get("down_probability") or 0,
                    payload.get("neutral_probability") or 0,
                )
            ),
            status="open",
        )
        self.session.add(prediction)
        await self.session.flush()
        self.session.add(
            PredictionFeature(
                prediction_id=prediction.id,
                feature_snapshot=payload.get("feature_snapshot") or {},
                captured_at=now,
            )
        )
        await self.session.flush()
        return prediction

    async def latest_model(self, name: str) -> ModelVersion | None:
        result = await self.session.execute(
            select(ModelVersion)
            .where(ModelVersion.name == name, ModelVersion.is_active.is_(True))
            .order_by(ModelVersion.trained_at.desc())
        )
        return result.scalars().first()

    async def performance_summary(self) -> dict:
        predictions = (await self.session.execute(select(Prediction))).scalars().all()
        return {
            "tracked_predictions": len(predictions),
            "open_predictions": sum(1 for row in predictions if row.status == "open"),
        }

    async def _deactivate_others(self, active: ModelVersion) -> None:
        result = await self.session.execute(
            select(ModelVersion).where(ModelVersion.name == active.name, ModelVersion.id != active.id)
        )
        for row in result.scalars().all():
            row.is_active = False
        await self.session.flush()

    async def _save_metrics(self, model_version_id: UUID, metadata: dict) -> None:
        now = datetime.now(tz=UTC)
        groups = metadata.get("metrics") or {}
        for split_name, values in groups.items():
            if not isinstance(values, dict):
                continue
            for metric_name, metric_value in values.items():
                self.session.add(
                    ModelMetric(
                        model_version_id=model_version_id,
                        metric_name=f"{split_name}_{metric_name}"[:64],
                        metric_value=Decimal(str(round(float(metric_value), 8))),
                        dataset_split="test",
                        evaluated_at=now,
                        details={"feature_importance": metadata.get("feature_importance")},
                    )
                )
        await self.session.flush()


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(float(value), 6)))
