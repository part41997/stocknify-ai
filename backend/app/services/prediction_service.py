"""Intraday and swing prediction service."""

from __future__ import annotations

import asyncio
from typing import Any

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.ml.artifacts import load_latest
from app.ml.features import build_intraday_dataset, build_swing_dataset, sector_index_code
from app.ml.inference import predict_intraday, predict_swing
from app.ml.repository import PredictionRepository
from app.ml.training import DISCLAIMER, train_intraday, train_swing
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError, ProviderNotFoundError
from app.providers.registry import get_provider
from app.providers.types import NormalizedCandle, StockSearchHit
from app.schemas.common import CapabilityStatus

logger = get_logger(__name__)


class PredictionService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        provider: MarketDataProvider | None = None,
    ) -> None:
        self.session = session
        self.provider = provider or get_provider()
        self.settings = get_settings()

    async def predict_combined(self, symbol: str, exchange: str = "NSE") -> dict[str, Any]:
        context = await self._context(symbol, exchange)
        resolved = str(context.get("symbol") or symbol).upper()
        if context.get("status") != "ok":
            rejected = {
                "status": context.get("status"),
                "reason": context.get("reason"),
                "detail": context.get("detail"),
            }
            return {
                "symbol": resolved,
                "query": symbol.strip(),
                "exchange": exchange.upper(),
                "intraday": rejected,
                "swing": rejected,
                "status": context.get("status"),
                "reason": context.get("reason"),
                "detail": context.get("detail"),
                "disclaimer": DISCLAIMER,
                "persisted": False,
            }
        intraday = await self._ensure_and_predict("intraday", context)
        swing = await self._ensure_and_predict("swing", context)
        persisted = False
        if self.session is not None:
            persisted = await self._persist(context, {"intraday": intraday, "swing": swing})
        response = {
            "symbol": resolved,
            "query": symbol.strip(),
            "exchange": exchange.upper(),
            "intraday": _public_prediction(intraday),
            "swing": _public_prediction(swing),
            "status": _combined_status(intraday, swing),
            "disclaimer": DISCLAIMER,
            "persisted": persisted,
            "details": {"intraday": intraday, "swing": swing},
        }
        return response

    async def predict_intraday(self, symbol: str, exchange: str = "NSE") -> dict[str, Any]:
        return await self.predict_horizon(symbol, "intraday", exchange)

    async def predict_swing(self, symbol: str, exchange: str = "NSE") -> dict[str, Any]:
        return await self.predict_horizon(symbol, "swing", exchange)

    async def predict_horizon(self, symbol: str, horizon: str, exchange: str = "NSE") -> dict[str, Any]:
        context = await self._context(symbol, exchange)
        if context.get("status") != "ok":
            rejected = {
                "status": context.get("status"),
                "reason": context.get("reason"),
                "detail": context.get("detail"),
                "symbol": symbol.upper(),
                "horizon": horizon,
                "disclaimer": DISCLAIMER,
                "persisted": False,
            }
            return rejected
        payload = await self._ensure_and_predict(horizon, context)
        persisted = False
        if self.session is not None:
            persisted = await self._persist(context, {horizon: payload})
        payload["symbol"] = symbol.upper()
        payload["persisted"] = persisted
        payload["disclaimer"] = payload.get("disclaimer") or DISCLAIMER
        return payload

    async def train(self, symbol: str, exchange: str = "NSE") -> dict[str, Any]:
        context = await self._context(symbol, exchange)
        if context.get("status") != "ok":
            return context
        intraday = train_intraday(context["intraday_dataset"], model_name=self.settings.intraday_model_name)
        swing = train_swing(context["swing_dataset"], model_name=self.settings.swing_model_name)
        persisted = False
        if self.session is not None:
            persisted = await self._persist_training(context, [intraday, swing])
        return {
            "symbol": symbol.upper(),
            "intraday": _training_summary(intraday),
            "swing": _training_summary(swing),
            "persisted": persisted,
            "disclaimer": DISCLAIMER,
        }

    async def performance_summary(self) -> dict[str, Any]:
        payload = {
            "status": "ok",
            "tracked_predictions": 0,
            "disclaimer": DISCLAIMER,
            "models": {
                "intraday": _artifact_summary(self.settings.intraday_model_name),
                "swing": _artifact_summary(self.settings.swing_model_name),
            },
        }
        if self.session is None:
            payload["database"] = "unavailable"
            return payload
        try:
            payload.update(await PredictionRepository(self.session).performance_summary())
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("prediction_performance_db_failed", error=str(exc))
            await self.session.rollback()
            payload["database"] = "unavailable"
        return payload

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="predictions",
            status="ready",
            message=(
                "Trains independent XGBoost intraday and swing classifiers with chronological splits, "
                "walk-forward validation, calibrated probabilities, and cost-aware backtests. "
                "Incomplete, stale, or untrained cases return rejected or research-only status."
            ),
        )

    async def _resolve_listing(self, query: str, exchange: str) -> dict[str, Any]:
        ticker = query.strip()
        if not ticker:
            return {
                "status": "rejected",
                "reason": "unresolved_symbol",
                "detail": "Enter an NSE/BSE symbol or company name.",
            }
        try:
            info = await asyncio.to_thread(self.provider.get_stock_info, ticker, exchange)
            return {
                "status": "ok",
                "symbol": info.symbol,
                "exchange": info.exchange or exchange.upper(),
                "name": info.name,
            }
        except (ProviderError, ProviderNotFoundError):
            pass
        try:
            hits = await asyncio.to_thread(self.provider.search_stock, ticker, exchange)
        except ProviderError as exc:
            return {
                "status": "rejected",
                "reason": "unresolved_symbol",
                "detail": str(exc),
            }
        if not hits:
            compact = ticker.replace(" ", "")
            if compact.upper() != ticker.upper():
                try:
                    info = await asyncio.to_thread(self.provider.get_stock_info, compact, exchange)
                    return {
                        "status": "ok",
                        "symbol": info.symbol,
                        "exchange": info.exchange or exchange.upper(),
                        "name": info.name,
                    }
                except (ProviderError, ProviderNotFoundError):
                    pass
            return {
                "status": "rejected",
                "reason": "unresolved_symbol",
                "detail": (
                    f"Unable to resolve '{ticker}' on {exchange.upper()}. "
                    "Use the exchange symbol, for example RELIANCE or VIKRAMSOLR."
                ),
            }
        hit = _best_hit(hits, ticker, exchange)
        return {
            "status": "ok",
            "symbol": hit.symbol,
            "exchange": hit.exchange,
            "name": hit.name,
        }

    async def _context(self, symbol: str, exchange: str) -> dict[str, Any]:
        resolved = await self._resolve_listing(symbol, exchange)
        if resolved.get("status") != "ok":
            return {**resolved, "disclaimer": DISCLAIMER}
        symbol = str(resolved["symbol"])
        exchange = str(resolved.get("exchange") or exchange)
        try:
            stock_batch = await asyncio.to_thread(self.provider.get_historical_prices, symbol, exchange, interval="1d")
            info = await asyncio.to_thread(self.provider.get_stock_info, symbol, exchange)
        except ProviderError as exc:
            return {
                "status": "rejected",
                "reason": "incomplete_data",
                "detail": str(exc),
                "symbol": symbol,
                "disclaimer": DISCLAIMER,
            }
        sector = getattr(info, "sector", None)
        nifty_batch = await asyncio.to_thread(self.provider.get_historical_prices, "NIFTY50", "NSE", interval="1d")
        sector_code = sector_index_code(sector)
        if sector_code == "NIFTY50":
            sector_batch = nifty_batch
        else:
            sector_batch = await asyncio.to_thread(
                self.provider.get_historical_prices, sector_code, "NSE", interval="1d"
            )
        stock = [_candle_row(candle) for candle in stock_batch.candles]
        nifty = [_candle_row(candle) for candle in nifty_batch.candles]
        sector_rows = [_candle_row(candle) for candle in sector_batch.candles]
        if not stock or not nifty:
            return {
                "status": "rejected",
                "reason": "incomplete_data",
                "detail": f"Price history is unavailable for {symbol} or NIFTY 50.",
                "symbol": symbol,
                "disclaimer": DISCLAIMER,
            }
        fundamentals: list[dict] = []
        news_sentiment = None
        social_sentiment = None
        events = None
        if self.session is not None:
            try:
                repository = PredictionRepository(self.session)
                stored = await repository.get_or_create_stock(symbol, exchange, sector)
                fundamentals = await repository.load_fundamentals(stored.id)
                news_map = await repository.load_sentiment_series(stored.id, "news")
                social_map = await repository.load_sentiment_series(stored.id, "social")
                event_map = await repository.load_event_series(stored.id)
                news_sentiment = pd.Series(news_map) if news_map else None
                social_sentiment = pd.Series(social_map) if social_map else None
                events = pd.Series(event_map) if event_map else None
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("prediction_db_context_failed", error=str(exc))
                await self.session.rollback()
        return {
            "status": "ok",
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "sector": sector,
            "stock": stock,
            "intraday_dataset": build_intraday_dataset(
                stock, nifty, sector_rows or nifty, news_sentiment=news_sentiment, social_sentiment=social_sentiment
            ),
            "swing_dataset": build_swing_dataset(
                stock,
                nifty,
                sector_rows or nifty,
                news_sentiment=news_sentiment,
                corporate_events=events,
                fundamentals=fundamentals,
            ),
        }

    async def _ensure_and_predict(self, horizon: str, context: dict[str, Any]) -> dict[str, Any]:
        model_name = self.settings.intraday_model_name if horizon == "intraday" else self.settings.swing_model_name
        dataset = context["intraday_dataset"] if horizon == "intraday" else context["swing_dataset"]
        if load_latest(model_name) is None:
            trained = (
                train_intraday(dataset, model_name=model_name)
                if horizon == "intraday"
                else train_swing(dataset, model_name=model_name)
            )
            if trained.get("status") != "trained":
                trained["disclaimer"] = DISCLAIMER
                return trained
        if horizon == "intraday":
            return predict_intraday(dataset, model_name=model_name)
        return predict_swing(dataset, model_name=model_name)

    async def _persist(self, context: dict[str, Any], payloads: dict[str, dict]) -> bool:
        if self.session is None:
            return False
        repository = PredictionRepository(self.session)
        try:
            stock = await repository.get_or_create_stock(context["symbol"], context["exchange"], context.get("sector"))
            wrote = False
            for horizon, payload in payloads.items():
                if payload.get("status") != "ok":
                    continue
                model_name = (
                    self.settings.intraday_model_name if horizon == "intraday" else self.settings.swing_model_name
                )
                version = await repository.latest_model(model_name)
                bundle = load_latest(model_name)
                if version is None and bundle is not None:
                    version = await repository.save_model_version(bundle["metadata"])
                if version is None:
                    continue
                await repository.save_prediction(
                    stock_id=stock.id,
                    model_version_id=version.id,
                    horizon=horizon,
                    payload=payload,
                )
                wrote = True
            await self.session.commit()
            return wrote
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("prediction_persist_failed", error=str(exc))
            await self.session.rollback()
            return False

    async def _persist_training(self, context: dict[str, Any], results: list[dict]) -> bool:
        if self.session is None:
            return False
        repository = PredictionRepository(self.session)
        try:
            await repository.get_or_create_stock(context["symbol"], context["exchange"], context.get("sector"))
            wrote = False
            for metadata in results:
                if metadata.get("status") == "trained":
                    await repository.save_model_version(metadata)
                    wrote = True
            await self.session.commit()
            return wrote
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("prediction_training_persist_failed", error=str(exc))
            await self.session.rollback()
            return False


def _best_hit(hits: list[StockSearchHit], query: str, exchange: str) -> StockSearchHit:
    wanted = query.strip().upper()
    compact = wanted.replace(" ", "")
    for hit in hits:
        if hit.symbol.upper() in {wanted, compact} and hit.exchange.upper() == exchange.upper():
            return hit
    for hit in hits:
        if hit.symbol.upper() in {wanted, compact}:
            return hit
    for hit in hits:
        if wanted in (hit.name or "").upper() or compact in (hit.name or "").upper().replace(" ", ""):
            return hit
    return hits[0]


def _candle_row(candle: NormalizedCandle) -> dict[str, Any]:
    return {
        "timestamp": candle.timestamp,
        "open": float(candle.open),
        "high": float(candle.high),
        "low": float(candle.low),
        "close": float(candle.close),
        "adjusted_close": float(candle.adjusted_close) if candle.adjusted_close is not None else float(candle.close),
        "volume": float(candle.volume),
    }


def _public_prediction(payload: dict[str, Any]) -> dict[str, Any] | None:
    if payload.get("status") != "ok":
        return {
            "status": payload.get("status"),
            "reason": payload.get("reason"),
            "detail": payload.get("detail"),
        }
    return {
        "direction": payload["direction"],
        "up_probability": payload["up_probability"],
        "down_probability": payload["down_probability"],
        "neutral_probability": payload["neutral_probability"],
    }


def _combined_status(intraday: dict[str, Any], swing: dict[str, Any]) -> str:
    statuses = {intraday.get("status"), swing.get("status")}
    if statuses == {"ok"}:
        return "ok"
    if "ok" in statuses:
        return "partial"
    if "rejected" in statuses:
        return "rejected"
    return "research_only"


def _training_summary(metadata: dict[str, Any]) -> dict[str, Any]:
    if metadata.get("status") != "trained":
        return metadata
    return {
        "status": "trained",
        "version": metadata.get("version"),
        "metrics": metadata.get("metrics"),
        "walk_forward": metadata.get("walk_forward"),
        "backtest": metadata.get("backtest"),
        "feature_importance": metadata.get("feature_importance"),
        "calibration": metadata.get("calibration"),
        "disclaimer": DISCLAIMER,
    }


def _artifact_summary(model_name: str) -> dict[str, Any]:
    bundle = load_latest(model_name)
    if bundle is None:
        return {"status": "research_only", "reason": "model_not_trained"}
    metadata = bundle["metadata"]
    return {
        "status": "trained",
        "version": bundle["version"],
        "metrics": metadata.get("metrics"),
        "feature_importance": metadata.get("feature_importance"),
        "backtest": metadata.get("backtest"),
    }
