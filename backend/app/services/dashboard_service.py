"""Dashboard snapshot assembled from live market, technical, and research data."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.models.prediction import Prediction
from app.models.stock import Stock
from app.research.jobs import job_store
from app.services.market_service import MarketService
from app.services.prediction_service import PredictionService
from app.services.technical_service import TechnicalService
from app.services.watchlist_service import WatchlistService

logger = get_logger(__name__)
UTC = timezone.utc
SCAN_UNIVERSE = [
    "RELIANCE",
    "TCS",
    "INFY",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "BHARTIARTL",
    "ITC",
    "LT",
    "HINDUNILVR",
]
_CACHE: dict[str, Any] = {"expires_at": None, "payload": None}


class DashboardService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        market: MarketService | None = None,
        technical: TechnicalService | None = None,
        predictions: PredictionService | None = None,
        watchlist: WatchlistService | None = None,
    ) -> None:
        self.session = session
        self.market = market or MarketService(session=session)
        self.technical = technical or TechnicalService(session=session)
        self.predictions = predictions or PredictionService(session=session)
        self.watchlist = watchlist or WatchlistService(session=session)

    async def snapshot(self) -> dict[str, Any]:
        now = datetime.now(tz=UTC)
        if _CACHE["payload"] is not None and _CACHE["expires_at"] and now < _CACHE["expires_at"]:
            cached = dict(_CACHE["payload"])
            cached["cached"] = True
            return cached

        overview = await self.market.get_overview()
        ranked = await self._rank_universe()
        watchlist = await self.watchlist.list_items()
        reports = self._latest_reports()
        history = await self.prediction_history()
        performance = await self.predictions.performance_summary()
        payload = {
            "status": "ok",
            "generated_at": now.isoformat(),
            "cached": False,
            "overview": overview,
            "top_bullish": ranked["bullish"],
            "top_bearish": ranked["bearish"],
            "scan_errors": ranked["errors"],
            "watchlist": watchlist,
            "latest_reports": reports,
            "intraday_predictions": _unique_predictions(history["items"], "intraday"),
            "swing_predictions": _unique_predictions(history["items"], "swing"),
            "prediction_history": history,
            "performance": performance,
            "disclaimer": (
                "Dashboard figures come from live backend APIs. "
                "Yahoo Finance is unofficial. Model estimates are not guaranteed."
            ),
        }
        _CACHE["payload"] = payload
        _CACHE["expires_at"] = now + timedelta(minutes=5)
        return payload

    async def prediction_history(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        database = "unavailable"
        if self.session is not None:
            try:
                result = await self.session.execute(
                    select(Prediction)
                    .options(selectinload(Prediction.stock), selectinload(Prediction.model_version))
                    .order_by(Prediction.predicted_at.desc())
                    .limit(50)
                )
                for row in result.scalars().all():
                    items.append(
                        {
                            "id": str(row.id),
                            "symbol": row.stock.symbol if row.stock is not None else None,
                            "exchange": row.stock.exchange if row.stock is not None else None,
                            "horizon": row.horizon,
                            "direction": row.direction,
                            "up_probability": float(row.probability_up) if row.probability_up is not None else None,
                            "down_probability": float(row.probability_down) if row.probability_down is not None else None,
                            "neutral_probability": float(row.probability_flat) if row.probability_flat is not None else None,
                            "predicted_at": row.predicted_at.isoformat(),
                            "model_version": row.model_version.version if row.model_version is not None else None,
                            "status": row.status,
                            "source": "postgresql",
                        }
                    )
                database = "ok"
            except (SQLAlchemyError, OSError, AttributeError) as exc:
                logger.warning("prediction_history_db_failed", error=str(exc))
                await self.session.rollback()
        if not items:
            items = self._history_from_jobs()
        if not items:
            items = self._history_from_monitor()
        return {
            "status": "ok" if items else "empty",
            "database": database,
            "items": items,
        }

    async def _rank_universe(self) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        async def score_symbol(symbol: str) -> None:
            try:
                report = await self.technical.get_indicators(symbol, interval="1d", exchange="NSE")
                quote = await self.market.get_quote(symbol, "NSE")
                if report.get("status") != "ok" or report.get("technical_score") is None:
                    errors.append({"symbol": symbol, "detail": report.get("status") or "insufficient_history"})
                    return
                rows.append(
                    {
                        "symbol": symbol,
                        "exchange": "NSE",
                        "name": quote.get("name") or symbol,
                        "last_price": quote.get("last_price"),
                        "change_pct": quote.get("change_pct"),
                        "technical_score": report.get("technical_score"),
                        "as_of": report.get("as_of"),
                    }
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("dashboard_scan_failed", symbol=symbol, error=str(exc))
                errors.append({"symbol": symbol, "detail": str(exc)})

        # Shared AsyncSession cannot run concurrent operations.
        for symbol in SCAN_UNIVERSE:
            await score_symbol(symbol)
        bullish = sorted(rows, key=lambda item: item["technical_score"], reverse=True)[:5]
        bearish = sorted(rows, key=lambda item: item["technical_score"])[:5]
        return {"bullish": bullish, "bearish": bearish, "errors": errors}

    def _latest_reports(self) -> list[dict[str, Any]]:
        reports = []
        for job in job_store.list_jobs():
            report = job.get("report")
            if not report or job.get("status") not in {"COMPLETED", "PARTIAL"}:
                continue
            reports.append(
                {
                    "job_id": job.get("id"),
                    "symbol": report.get("symbol") or job.get("symbol"),
                    "exchange": report.get("exchange") or job.get("exchange"),
                    "status": job.get("status"),
                    "generated_at": report.get("generated_at") or job.get("finished_at"),
                    "summary": report.get("summary"),
                    "coverage": report.get("coverage"),
                }
            )
        unique: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for report in reports:
            key = (str(report.get("symbol") or ""), str(report.get("exchange") or ""))
            if key in seen:
                continue
            seen.add(key)
            unique.append(report)
        return unique[:8]

    def _history_from_jobs(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for job in job_store.list_jobs():
            report = job.get("report") or {}
            predictions = report.get("predictions") or {}
            for horizon in ("intraday", "swing"):
                payload = predictions.get(horizon) or {}
                if not payload.get("direction"):
                    continue
                items.append(
                    {
                        "id": f"{job.get('id')}-{horizon}",
                        "symbol": report.get("symbol") or job.get("symbol"),
                        "exchange": report.get("exchange") or job.get("exchange"),
                        "horizon": horizon,
                        "direction": payload.get("direction"),
                        "up_probability": payload.get("up_probability"),
                        "down_probability": payload.get("down_probability"),
                        "neutral_probability": payload.get("neutral_probability"),
                        "predicted_at": payload.get("as_of") or report.get("generated_at"),
                        "model_version": payload.get("model_version"),
                        "status": payload.get("status") or job.get("status"),
                        "source": "research_job",
                    }
                )
        return items

    def _history_from_monitor(self) -> list[dict[str, Any]]:
        from app.scheduler.store import monitor_store

        items: list[dict[str, Any]] = []
        for row in monitor_store.list_predictions():
            if not row.get("direction"):
                continue
            items.append(
                {
                    "id": row.get("id"),
                    "symbol": row.get("symbol"),
                    "exchange": row.get("exchange"),
                    "horizon": row.get("horizon"),
                    "direction": row.get("direction"),
                    "up_probability": row.get("up_probability"),
                    "down_probability": row.get("down_probability"),
                    "neutral_probability": row.get("neutral_probability"),
                    "predicted_at": row.get("as_of") or row.get("stored_at"),
                    "model_version": row.get("model_version"),
                    "status": row.get("status"),
                    "source": "monitor_store",
                }
            )
        return items


def _unique_predictions(items: list[dict[str, Any]], horizon: str) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in items:
        if row.get("horizon") != horizon:
            continue
        key = str(row.get("symbol") or row.get("id"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
        if len(unique) >= 8:
            break
    return unique
