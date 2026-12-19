"""Evaluate finished predictions and build performance reports. Never retrains models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.ml.training import DISCLAIMER
from app.ml.validation import detect_deterioration, evaluate_prediction, period_reports, summarize_evaluations
from app.ml.validation_store import validation_store
from app.models.prediction import Prediction, PredictionOutcome
from app.providers.registry import get_provider
from app.scheduler.calendar import now_ist
from app.scheduler.store import monitor_store
from app.services.collector import MarketDataCollector

logger = get_logger(__name__)


class ValidationService:
    def __init__(self, session: AsyncSession | None = None) -> None:
        self.session = session
        self.provider = get_provider()

    async def run(self, now: datetime | None = None) -> dict[str, Any]:
        current = now_ist(now)
        predictions = await self._load_predictions()
        price_cache: dict[str, list[dict[str, Any]]] = {}
        nifty = await self._candles("NIFTY50", "NSE", price_cache)
        stored = []
        skipped_pending = 0
        for prediction in predictions:
            existing = validation_store.get(str(prediction.get("id")))
            if existing and existing.get("status") == "evaluated":
                stored.append(existing)
                continue
            candles = await self._candles(str(prediction.get("symbol")), str(prediction.get("exchange") or "NSE"), price_cache)
            sector = prediction.get("sector") or await self._sector(str(prediction.get("symbol")), str(prediction.get("exchange") or "NSE"))
            result = evaluate_prediction(
                prediction,
                candles,
                now=current,
                nifty_candles=nifty,
                sector=sector,
            )
            if result.get("status") == "pending":
                skipped_pending += 1
                continue
            saved = validation_store.save(result)
            stored.append(saved)
            await self._persist_outcome(prediction, saved)
        report = self.report()
        report["run"] = {
            "evaluated_now": sum(1 for row in stored if row.get("status") == "evaluated"),
            "pending_skipped": skipped_pending,
            "retrained": False,
        }
        return report

    def report(self) -> dict[str, Any]:
        rows = validation_store.list_results()
        predictions = monitor_store.list_predictions(limit=5000)
        summary = summarize_evaluations(rows, total_predictions=max(len(predictions), len(rows)))
        return {
            "status": "ok",
            "disclaimer": DISCLAIMER,
            "retrained": False,
            "summary": summary,
            "weekly": period_reports(rows, "weekly"),
            "monthly": period_reports(rows, "monthly"),
            "deterioration": detect_deterioration(rows),
            "results": rows[-100:],
        }

    async def _load_predictions(self) -> list[dict[str, Any]]:
        rows = []
        seen: set[str] = set()
        for item in monitor_store.list_predictions(limit=5000):
            key = str(item.get("id"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(item)
        if self.session is None:
            return rows
        try:
            result = await self.session.execute(
                select(Prediction).options(selectinload(Prediction.stock), selectinload(Prediction.model_version))
            )
            for row in result.scalars().all():
                key = str(row.id)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(
                    {
                        "id": key,
                        "symbol": row.stock.symbol if row.stock is not None else None,
                        "exchange": row.stock.exchange if row.stock is not None else "NSE",
                        "sector": row.stock.sector if row.stock is not None else None,
                        "horizon": row.horizon,
                        "status": "ok" if row.direction else "rejected",
                        "direction": row.direction,
                        "up_probability": float(row.probability_up) if row.probability_up is not None else None,
                        "down_probability": float(row.probability_down) if row.probability_down is not None else None,
                        "neutral_probability": float(row.probability_flat) if row.probability_flat is not None else None,
                        "predicted_at": row.predicted_at.isoformat(),
                        "as_of": row.predicted_at.isoformat(),
                        "model_version": row.model_version.version if row.model_version is not None else None,
                    }
                )
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("validation_db_read_failed", error=str(exc))
            await self.session.rollback()
        return rows

    async def _candles(self, symbol: str, exchange: str, cache: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
        key = f"{exchange}:{symbol}"
        if key in cache:
            return cache[key]
        collector = MarketDataCollector(self.provider, None)
        try:
            batch = await collector.collect_historical_prices(symbol, exchange, interval="1d")
            candles = [
                {
                    "timestamp": candle.timestamp.isoformat(),
                    "trade_date": candle.trade_date.isoformat(),
                    "open": float(candle.open),
                    "high": float(candle.high),
                    "low": float(candle.low),
                    "close": float(candle.close),
                    "adjusted_close": float(candle.adjusted_close) if candle.adjusted_close is not None else float(candle.close),
                    "volume": candle.volume,
                }
                for candle in batch.candles
            ]
        except Exception as exc:  # noqa: BLE001
            logger.warning("validation_price_fetch_failed", symbol=symbol, error=str(exc))
            candles = []
        cache[key] = candles
        return candles

    async def _sector(self, symbol: str, exchange: str) -> str | None:
        try:
            import asyncio

            info = await asyncio.to_thread(self.provider.get_stock_info, symbol, exchange)
            return getattr(info, "sector", None)
        except Exception as exc:  # noqa: BLE001
            logger.info("validation_sector_unavailable", symbol=symbol, error=str(exc))
            return None

    async def _persist_outcome(self, prediction: dict[str, Any], result: dict[str, Any]) -> None:
        if self.session is None or result.get("status") != "evaluated":
            return
        prediction_id = prediction.get("id")
        if not prediction_id:
            return
        try:
            from uuid import UUID

            row = await self.session.get(Prediction, UUID(str(prediction_id)))
            if row is None:
                return
            existing = await self.session.execute(select(PredictionOutcome).where(PredictionOutcome.prediction_id == row.id))
            if existing.scalar_one_or_none() is not None:
                return
            self.session.add(
                PredictionOutcome(
                    prediction_id=row.id,
                    realized_return=result.get("actual_return"),
                    realized_direction=result.get("actual_direction"),
                    was_correct=result.get("was_correct"),
                    evaluated_at=now_ist(),
                    details=result,
                )
            )
            row.status = "evaluated"
            await self.session.commit()
        except (SQLAlchemyError, OSError, ValueError) as exc:
            logger.warning("validation_outcome_persist_failed", error=str(exc))
            await self.session.rollback()
