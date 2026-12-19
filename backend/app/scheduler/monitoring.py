"""Live market monitoring jobs for watchlist symbols."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.exceptions import ProviderError
from app.providers.registry import get_provider
from app.providers.tickers import INDEX_UNIVERSE
from app.providers.types import YAHOO_DISCLAIMER
from app.scheduler.alerts import material_change
from app.scheduler.calendar import calendar_status, is_market_session, is_trading_day, now_ist
from app.scheduler.freshness import freshness_payload
from app.scheduler.hub import dashboard_hub
from app.scheduler.persist import log_data_source
from app.scheduler.session import close_optional_session, open_optional_session
from app.scheduler.store import monitor_store
from app.services.collector import MarketDataCollector
from app.services.dashboard_service import _CACHE
from app.services.financial_service import FinancialService
from app.services.market_repository import MarketDataRepository
from app.services.news_service import NewsService
from app.services.ollama_service import OllamaService
from app.services.prediction_service import PredictionService
from app.services.sentiment_service import SentimentService
from app.services.technical_service import TechnicalService
from app.services.validation_service import ValidationService
from app.services.watchlist_service import WatchlistService

logger = get_logger(__name__)
SWING_REASONS = {"morning", "closing", "daily_refresh", "new_daily_bar"}


class MonitoringService:
    def __init__(self, session: AsyncSession | None = None) -> None:
        self.session = session
        self.settings = get_settings()
        self.provider = get_provider()
        self.ollama = OllamaService(self.settings)

    async def historical_company_refresh(self) -> dict[str, Any]:
        symbols = await self._watchlist()
        results = []
        for code in INDEX_UNIVERSE:
            results.append(await self._collect_history(code, "NSE"))
        for item in symbols:
            history = await self._collect_history(item["symbol"], item["exchange"])
            financials = await self._collect_financials(item["symbol"], item["exchange"])
            results.append({"symbol": item["symbol"], "history": history, "financials": financials})
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="historical_company_refresh")
        return {"symbols": [item["symbol"] for item in symbols], "results": results, "data_label": "delayed", "live": False}

    async def news_collection(self) -> dict[str, Any]:
        symbols = await self._watchlist()
        service = NewsService(session=self.session, ollama=self.ollama)
        results = []
        for item in symbols:
            started = now_ist()
            try:
                report = await service.research(item["symbol"], company_name=item.get("name"), exchange=item["exchange"])
                status = report.get("status") or "ok"
                monitor_store.update_provider(
                    "google_news",
                    {"status": status, "last_success_at": now_ist().isoformat(), "last_error": None},
                )
                await log_data_source(
                    self.session,
                    source_name="google_news",
                    operation="news_collection",
                    status=status,
                    records_fetched=len(report.get("articles") or report.get("items") or []),
                    request_meta={"symbol": item["symbol"]},
                    started_at=started,
                )
                results.append({"symbol": item["symbol"], "status": status})
            except Exception as exc:  # noqa: BLE001
                monitor_store.update_provider("google_news", {"status": "unavailable", "last_error": str(exc)})
                results.append({"symbol": item["symbol"], "status": "unavailable", "detail": str(exc)})
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="news_collection")
        return {"symbols": [item["symbol"] for item in symbols], "results": results}

    async def social_sentiment(self) -> dict[str, Any]:
        symbols = await self._watchlist()
        service = SentimentService(session=self.session, ollama=self.ollama)
        results = []
        for item in symbols:
            started = now_ist()
            try:
                report = await service.get_sentiment(item["symbol"], company_name=item.get("name"), exchange=item["exchange"])
                status = report.get("status") or "ok"
                monitor_store.update_provider(
                    "reddit",
                    {"status": status, "last_success_at": now_ist().isoformat(), "last_error": None},
                )
                await log_data_source(
                    self.session,
                    source_name="reddit",
                    operation="social_sentiment",
                    status=status,
                    records_fetched=len(report.get("posts") or report.get("items") or []),
                    request_meta={"symbol": item["symbol"]},
                    started_at=started,
                )
                results.append({"symbol": item["symbol"], "status": status})
            except Exception as exc:  # noqa: BLE001
                monitor_store.update_provider("reddit", {"status": "unavailable", "last_error": str(exc)})
                results.append({"symbol": item["symbol"], "status": "unavailable", "detail": str(exc)})
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="social_sentiment")
        ollama_ok = await self.ollama.is_available()
        monitor_store.update_provider(
            "ollama",
            {"status": "ok" if ollama_ok else "unavailable", "last_success_at": now_ist().isoformat() if ollama_ok else None},
        )
        return {"symbols": [item["symbol"] for item in symbols], "results": results}

    async def technical_research(self) -> dict[str, Any]:
        symbols = await self._watchlist()
        service = TechnicalService(session=self.session, provider=self.provider)
        results = []
        for item in symbols:
            daily = await service.get_indicators(item["symbol"], interval="1d", exchange=item["exchange"])
            five = await service.get_indicators(item["symbol"], interval="5m", exchange=item["exchange"])
            results.append(
                {
                    "symbol": item["symbol"],
                    "daily_status": daily.get("status"),
                    "daily_score": daily.get("technical_score"),
                    "five_minute_status": five.get("status"),
                    "five_minute_score": five.get("technical_score"),
                    "data_label": "delayed",
                    "live": False,
                }
            )
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="technical_research")
        return {"symbols": [item["symbol"] for item in symbols], "results": results, "data_label": "delayed", "live": False}

    async def morning_predictions(self) -> dict[str, Any]:
        return await self._predict_watchlist(include_intraday=True, include_swing=True, reason="morning")

    async def start_market_monitoring(self) -> dict[str, Any]:
        monitor_store.set_monitoring_active(True)
        prices = await self.price_updates()
        return {"monitoring_active": True, "prices": prices, "market_status": calendar_status()}

    async def price_updates(self) -> dict[str, Any]:
        if not is_market_session():
            return {"status": "skipped", "reason": "outside_session", "market_status": calendar_status()}
        symbols = await self._watchlist()
        technical = TechnicalService(session=self.session, provider=self.provider)
        snapshots = []
        for item in symbols:
            snapshot = await self._collect_five_minute(item["symbol"], item["exchange"])
            indicators = await technical.get_indicators(item["symbol"], interval="5m", exchange=item["exchange"])
            snapshot["technical_status"] = indicators.get("status")
            snapshot["technical_score"] = indicators.get("technical_score")
            monitor_store.set_watch_snapshot(item["symbol"], snapshot)
            snapshots.append(snapshot)
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="price_updates")
        self._invalidate_dashboard_cache()
        return {
            "status": "ok",
            "symbols": [item["symbol"] for item in symbols],
            "snapshots": snapshots,
            "data_label": "delayed",
            "live": False,
            "disclaimer": YAHOO_DISCLAIMER,
        }

    async def intraday_prediction_refresh(self) -> dict[str, Any]:
        if not is_trading_day():
            return {"status": "skipped", "reason": "non_trading_day", "market_status": calendar_status()}
        if not is_market_session():
            return {"status": "skipped", "reason": "outside_session", "market_status": calendar_status()}
        prices = await self.price_updates()
        predictions = await self._predict_watchlist(include_intraday=True, include_swing=False, reason="intraday_refresh")
        swing = await self._maybe_swing_updates(reason="new_daily_bar")
        return {"prices": prices, "intraday": predictions, "swing": swing}

    async def closing_evaluation(self) -> dict[str, Any]:
        symbols = await self._watchlist()
        evaluations = []
        for item in symbols:
            snapshot = await self._collect_five_minute(item["symbol"], item["exchange"])
            last = monitor_store.last_prediction(item["symbol"], "intraday")
            evaluation = self._evaluate_close(item["symbol"], snapshot, last)
            evaluations.append(evaluation)
        swing = await self._predict_watchlist(include_intraday=True, include_swing=True, reason="closing")
        validation = await ValidationService(session=self.session).run()
        monitor_store.set_monitoring_active(False)
        return {
            "evaluations": evaluations,
            "predictions": swing,
            "validation": {
                "evaluated": (validation.get("summary") or {}).get("evaluated"),
                "pending": (validation.get("summary") or {}).get("pending"),
                "retrained": False,
            },
            "data_label": "delayed",
            "live": False,
        }

    async def daily_report(self) -> dict[str, Any]:
        state = monitor_store.snapshot()
        report = {
            "generated_at": now_ist().isoformat(),
            "market_status": calendar_status(),
            "jobs": state.get("jobs") or {},
            "alerts": (state.get("alerts") or [])[:20],
            "provider_health": state.get("provider_health") or {},
            "watch_snapshots": state.get("watch_snapshots") or {},
            "prediction_count": len(state.get("last_predictions") or {}),
            "data_label": "delayed",
            "live": False,
            "disclaimer": YAHOO_DISCLAIMER,
        }
        validation = await ValidationService(session=self.session).run()
        report["validation"] = {
            "summary": validation.get("summary"),
            "deterioration": validation.get("deterioration"),
            "retrained": False,
        }
        monitor_store.add_daily_report(report)
        return report

    async def _predict_watchlist(self, *, include_intraday: bool, include_swing: bool, reason: str) -> dict[str, Any]:
        if not is_trading_day():
            monitor_store.log("predictions_skipped_holiday", reason=reason, market_status=calendar_status())
            return {"status": "skipped", "reason": "non_trading_day", "market_status": calendar_status()}
        symbols = await self._watchlist()
        return await self._predict_symbols(
            symbols,
            include_intraday=include_intraday,
            include_swing=include_swing,
            reason=reason,
        )

    async def _predict_symbols(
        self,
        symbols: list[dict[str, Any]],
        *,
        include_intraday: bool,
        include_swing: bool,
        reason: str,
    ) -> dict[str, Any]:
        service = PredictionService(session=self.session, provider=self.provider)
        results = []
        alerts = []
        for item in symbols:
            stored = []
            persisted = False
            status = "ok"
            if include_intraday and include_swing and reason in SWING_REASONS:
                combined = await service.predict_combined(item["symbol"], item["exchange"])
                persisted = bool(combined.get("persisted"))
                status = combined.get("status") or status
                stored.append(self._store_horizon(item, combined, "intraday", reason))
                stored.append(self._store_horizon(item, combined, "swing", reason))
            else:
                if include_intraday:
                    payload = await service.predict_horizon(item["symbol"], "intraday", item["exchange"])
                    persisted = persisted or bool(payload.get("persisted"))
                    status = payload.get("status") or status
                    stored.append(self._store_horizon(item, {"details": {"intraday": payload}, "intraday": payload, "persisted": payload.get("persisted"), "disclaimer": payload.get("disclaimer"), "status": payload.get("status")}, "intraday", reason))
                if include_swing and reason in SWING_REASONS:
                    payload = await service.predict_horizon(item["symbol"], "swing", item["exchange"])
                    persisted = persisted or bool(payload.get("persisted"))
                    status = payload.get("status") or status
                    stored.append(self._store_horizon(item, {"details": {"swing": payload}, "swing": payload, "persisted": payload.get("persisted"), "disclaimer": payload.get("disclaimer"), "status": payload.get("status")}, "swing", reason))
            for row in stored:
                if row.get("alert"):
                    alerts.append(row["alert"])
            results.append({"symbol": item["symbol"], "status": status, "stored": stored, "persisted": persisted})
        if not symbols:
            monitor_store.log("watchlist_empty", job_key="predictions", reason=reason)
        self._invalidate_dashboard_cache()
        return {"status": "ok", "reason": reason, "results": results, "alerts": alerts}

    async def _maybe_swing_updates(self, *, reason: str) -> dict[str, Any]:
        symbols = await self._watchlist()
        relevant = []
        for item in symbols:
            history = await self._collect_history(item["symbol"], item["exchange"])
            latest = str(history.get("latest_timestamp") or "")[:10]
            previous = (monitor_store.snapshot().get("watch_snapshots") or {}).get(item["symbol"]) or {}
            previous_daily = str(previous.get("daily_timestamp") or "")[:10]
            if latest and latest != previous_daily:
                relevant.append(item)
                snapshot = dict(previous)
                snapshot["daily_timestamp"] = latest
                monitor_store.set_watch_snapshot(item["symbol"], snapshot)
        if not relevant:
            return {"status": "skipped", "reason": "swing_not_relevant"}
        return await self._predict_symbols(relevant, include_intraday=False, include_swing=True, reason=reason)

    def _store_horizon(self, item: dict[str, Any], combined: dict[str, Any], horizon: str, reason: str) -> dict[str, Any]:
        details = (combined.get("details") or {}).get(horizon) or combined.get(horizon) or {}
        public = combined.get(horizon) if isinstance(combined.get(horizon), dict) else details
        payload = {
            "symbol": item["symbol"],
            "exchange": item["exchange"],
            "horizon": horizon,
            "reason": reason,
            "status": details.get("status") or public.get("status") or combined.get("status"),
            "direction": details.get("direction") or public.get("direction"),
            "up_probability": details.get("up_probability") or public.get("up_probability"),
            "down_probability": details.get("down_probability") or public.get("down_probability"),
            "neutral_probability": details.get("neutral_probability") or public.get("neutral_probability"),
            "model_version": details.get("model_version"),
            "as_of": details.get("as_of"),
            "feature_snapshot": details.get("feature_snapshot"),
            "persisted_db": bool(combined.get("persisted")),
            "data_label": "delayed",
            "live": False,
            "disclaimer": combined.get("disclaimer"),
        }
        previous = monitor_store.last_prediction(item["symbol"], horizon)
        monitor_store.store_prediction(payload)
        change = material_change(previous, payload)
        alert = None
        if change:
            alert = monitor_store.add_alert(
                {
                    "symbol": item["symbol"],
                    "exchange": item["exchange"],
                    "horizon": horizon,
                    "type": "prediction_change",
                    **change,
                }
            )
            monitor_store.log("prediction_alert", symbol=item["symbol"], horizon=horizon, reasons=change["reasons"])
        return {"horizon": horizon, "status": payload["status"], "direction": payload["direction"], "alert": alert}

    async def _watchlist(self) -> list[dict[str, Any]]:
        payload = await WatchlistService(session=self.session).list_items()
        return list(payload.get("items") or [])

    async def _collect_history(self, symbol: str, exchange: str) -> dict[str, Any]:
        started = now_ist()
        repository = MarketDataRepository(self.session) if self.session is not None else None
        collector = MarketDataCollector(self.provider, repository)
        try:
            batch = await collector.collect_historical_prices(symbol, exchange, interval="1d")
            if self.session is not None:
                await self.session.commit()
            latest = batch.candles[-1].timestamp.isoformat() if batch.candles else None
            payload = freshness_payload(
                provider=batch.provider,
                quality_status=batch.quality_status,
                is_stale=batch.is_stale,
                available=bool(batch.candles),
                latest_timestamp=latest,
                candle_count=len(batch.candles),
                disclaimer=batch.disclaimer,
            )
            payload["symbol"] = symbol
            monitor_store.update_provider(
                "yahoo",
                {
                    "status": "ok" if batch.candles else "unavailable",
                    "data_label": payload["data_label"],
                    "live": False,
                    "last_success_at": now_ist().isoformat(),
                    "last_error": None,
                    "disclaimer": YAHOO_DISCLAIMER,
                },
            )
            await log_data_source(
                self.session,
                source_name="yahoo",
                operation="historical_refresh",
                status=payload["data_label"],
                records_fetched=len(batch.candles),
                request_meta={"symbol": symbol, "interval": "1d"},
                started_at=started,
            )
            return payload
        except (ProviderError, Exception) as exc:  # noqa: BLE001
            if self.session is not None:
                await self.session.rollback()
            monitor_store.update_provider("yahoo", {"status": "unavailable", "last_error": str(exc), "live": False, "data_label": "unavailable"})
            await log_data_source(
                self.session,
                source_name="yahoo",
                operation="historical_refresh",
                status="unavailable",
                error_message=str(exc),
                request_meta={"symbol": symbol, "interval": "1d"},
                started_at=started,
            )
            return freshness_payload(available=False) | {"symbol": symbol, "error": str(exc)}

    async def _collect_five_minute(self, symbol: str, exchange: str) -> dict[str, Any]:
        started = now_ist()
        repository = MarketDataRepository(self.session) if self.session is not None else None
        collector = MarketDataCollector(self.provider, repository)
        try:
            batch = await collector.collect_intraday_prices(symbol, exchange, interval="5m")
            if self.session is not None:
                await self.session.commit()
            latest = batch.candles[-1] if batch.candles else None
            payload = freshness_payload(
                provider=batch.provider,
                quality_status=batch.quality_status,
                is_stale=batch.is_stale,
                available=bool(batch.candles),
                latest_timestamp=latest.timestamp.isoformat() if latest else None,
                candle_count=len(batch.candles),
                disclaimer=batch.disclaimer,
            )
            payload.update(
                {
                    "symbol": symbol,
                    "exchange": exchange,
                    "interval": "5m",
                    "last_price": float(latest.close) if latest else None,
                    "session_open": float(batch.candles[0].open) if batch.candles else None,
                    "session_close": float(latest.close) if latest else None,
                    "updated_at": now_ist().isoformat(),
                }
            )
            monitor_store.update_provider(
                "yahoo",
                {
                    "status": "ok" if batch.candles else "unavailable",
                    "data_label": payload["data_label"],
                    "live": False,
                    "last_success_at": now_ist().isoformat(),
                    "last_error": None,
                    "disclaimer": YAHOO_DISCLAIMER,
                },
            )
            await log_data_source(
                self.session,
                source_name="yahoo",
                operation="five_minute_candles",
                status=payload["data_label"],
                records_fetched=len(batch.candles),
                request_meta={"symbol": symbol, "interval": "5m"},
                started_at=started,
            )
            return payload
        except (ProviderError, Exception) as exc:  # noqa: BLE001
            if self.session is not None:
                await self.session.rollback()
            monitor_store.update_provider("yahoo", {"status": "unavailable", "last_error": str(exc), "live": False, "data_label": "unavailable"})
            payload = freshness_payload(available=False)
            payload.update({"symbol": symbol, "exchange": exchange, "interval": "5m", "error": str(exc)})
            return payload

    async def _collect_financials(self, symbol: str, exchange: str) -> dict[str, Any]:
        try:
            report = await FinancialService(session=self.session).collect(symbol, exchange)
            return {
                "status": "ok" if report.get("quarters") or report.get("retrieval") else report.get("status") or "ok",
                "upload_required": bool((report.get("retrieval") or {}).get("upload_required") or report.get("upload_required")),
            }
        except Exception as exc:  # noqa: BLE001
            return {"status": "unavailable", "detail": str(exc)}

    def _evaluate_close(self, symbol: str, snapshot: dict[str, Any], prediction: dict[str, Any] | None) -> dict[str, Any]:
        open_price = snapshot.get("session_open")
        close_price = snapshot.get("session_close")
        actual = None
        if open_price is not None and close_price is not None:
            if close_price > open_price:
                actual = "UP"
            elif close_price < open_price:
                actual = "DOWN"
            else:
                actual = "NEUTRAL"
        predicted = prediction.get("direction") if prediction else None
        return {
            "symbol": symbol,
            "predicted": predicted,
            "actual": actual,
            "matched": predicted == actual if predicted and actual else None,
            "data_label": snapshot.get("data_label"),
            "live": False,
            "latest_timestamp": snapshot.get("latest_timestamp"),
        }

    def _invalidate_dashboard_cache(self) -> None:
        _CACHE["expires_at"] = None
        _CACHE["payload"] = None


async def run_with_session(callback) -> dict[str, Any]:
    session = await open_optional_session()
    try:
        service = MonitoringService(session=session)
        result = await callback(service)
        await dashboard_hub.broadcast(
            {
                "type": "monitor_update",
                "generated_at": now_ist().isoformat(),
                "market_status": calendar_status(),
                "data_label": "delayed",
                "live": False,
                "monitoring_active": monitor_store.snapshot().get("monitoring_active"),
                "watch_snapshots": monitor_store.snapshot().get("watch_snapshots"),
                "alerts": (monitor_store.snapshot().get("alerts") or [])[:10],
            }
        )
        return result
    finally:
        await close_optional_session(session)
