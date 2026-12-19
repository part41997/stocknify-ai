"""Technical analysis engine for daily, 15-minute, and 5-minute candles."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

from app.technical.candles import (
    CandleValidationError,
    apply_as_of,
    candles_to_frame,
    validate_history,
)
from app.technical.indicators import add_indicators, last_number, price_momentum
from app.technical.levels import support_resistance
from app.technical.score import technical_score
from app.technical.signals import detect_signals

UTC = timezone.utc
DAILY_MOMENTUM_LOOKBACK = 10
FIVE_MINUTE_MOMENTUM_LOOKBACK = 12


class TechnicalAnalysisEngine:
    def analyse(
        self,
        candles: list[dict[str, Any]] | pd.DataFrame,
        *,
        symbol: str,
        interval: str,
        exchange: str = "NSE",
        as_of: datetime | None = None,
        daily_candles: list[dict[str, Any]] | pd.DataFrame | None = None,
        five_minute_candles: list[dict[str, Any]] | pd.DataFrame | None = None,
    ) -> dict[str, Any]:
        frame = apply_as_of(candles_to_frame(candles), as_of)
        history = validate_history(frame, interval)
        generated_at = datetime.now(tz=UTC).isoformat()
        if not history["sufficient"]:
            return {
                "symbol": symbol.upper(),
                "exchange": exchange.upper(),
                "interval": interval,
                "status": "insufficient_history",
                "generated_at": generated_at,
                "as_of": history["last_timestamp"],
                "history": history,
                "indicators": {},
                "bullish_signals": [],
                "bearish_signals": [],
                "neutral_signals": [],
                "technical_score": None,
                "supporting_evidence": [
                    f"Need at least {history['required_candles']} {interval} candles; "
                    f"{history['available_candles']} complete candles are available."
                ],
                "momentum": {"daily_pct": None, "momentum_5m_pct": None},
                "levels": {"support": None, "resistance": None, "supports": [], "resistances": []},
            }

        enriched = add_indicators(frame)
        indicators = _latest_indicators(enriched)
        levels = support_resistance(enriched)
        signals = detect_signals(enriched)
        momentum = self._momentum(
            interval=interval,
            current=enriched,
            daily_candles=daily_candles,
            five_minute_candles=five_minute_candles,
            as_of=as_of,
        )
        scored = technical_score({**indicators, "open": last_number(enriched["open"])}, signals, momentum)
        evidence = _evidence(indicators, levels, signals, momentum, history)
        return {
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "interval": interval,
            "status": "ok",
            "generated_at": generated_at,
            "as_of": history["last_timestamp"],
            "history": history,
            "indicators": indicators,
            "bullish_signals": signals["bullish"],
            "bearish_signals": signals["bearish"],
            "neutral_signals": signals["neutral"],
            "technical_score": scored["score"],
            "score_components": scored["components"],
            "supporting_evidence": evidence,
            "momentum": momentum,
            "levels": levels,
            "notes": [
                "Indicators use only candles at or before the as-of timestamp.",
                "VWAP is calculated from the current Asia/Kolkata session only.",
                "Missing prices are dropped. Missing values are left blank.",
            ],
        }

    def _momentum(
        self,
        *,
        interval: str,
        current: pd.DataFrame,
        daily_candles: list[dict[str, Any]] | pd.DataFrame | None,
        five_minute_candles: list[dict[str, Any]] | pd.DataFrame | None,
        as_of: datetime | None,
    ) -> dict[str, Any]:
        daily_pct = None
        momentum_5m = None
        daily_status = "unavailable"
        five_status = "unavailable"

        daily_frame = current if interval == "1d" else _optional_frame(daily_candles, as_of)
        if daily_frame is not None and len(daily_frame) > DAILY_MOMENTUM_LOOKBACK:
            daily_pct = last_number(price_momentum(daily_frame["close"], DAILY_MOMENTUM_LOOKBACK))
            daily_status = "ok" if daily_pct is not None else "insufficient_history"
        elif daily_frame is not None:
            daily_status = "insufficient_history"

        five_frame = current if interval == "5m" else _optional_frame(five_minute_candles, as_of)
        if five_frame is not None and len(five_frame) > FIVE_MINUTE_MOMENTUM_LOOKBACK:
            momentum_5m = last_number(price_momentum(five_frame["close"], FIVE_MINUTE_MOMENTUM_LOOKBACK))
            five_status = "ok" if momentum_5m is not None else "insufficient_history"
        elif five_frame is not None:
            five_status = "insufficient_history"

        return {
            "daily_pct": daily_pct,
            "daily_lookback_bars": DAILY_MOMENTUM_LOOKBACK,
            "daily_status": daily_status,
            "momentum_5m_pct": momentum_5m,
            "momentum_5m_lookback_bars": FIVE_MINUTE_MOMENTUM_LOOKBACK,
            "momentum_5m_status": five_status,
        }


def analyse_technical(**kwargs: Any) -> dict[str, Any]:
    return TechnicalAnalysisEngine().analyse(**kwargs)


def _optional_frame(
    candles: list[dict[str, Any]] | pd.DataFrame | None,
    as_of: datetime | None,
) -> pd.DataFrame | None:
    if candles is None:
        return None
    try:
        frame = apply_as_of(candles_to_frame(candles), as_of)
    except CandleValidationError:
        return None
    return frame


def _latest_indicators(frame: pd.DataFrame) -> dict[str, float | None]:
    names = (
        "close",
        "rsi_14",
        "macd",
        "macd_signal",
        "macd_hist",
        "ema_9",
        "ema_20",
        "ema_50",
        "sma_50",
        "sma_200",
        "vwap",
        "atr_14",
        "volume_ma",
        "relative_volume",
    )
    payload = {name: last_number(frame[name]) for name in names}
    payload["volume"] = last_number(frame["volume"])
    return payload


def _evidence(
    indicators: dict[str, float | None],
    levels: dict[str, Any],
    signals: dict[str, list[dict[str, Any]]],
    momentum: dict[str, Any],
    history: dict[str, Any],
) -> list[str]:
    evidence = [
        f"Used {history['available_candles']} complete {history['interval']} candles.",
    ]
    if indicators.get("rsi_14") is not None:
        evidence.append(f"RSI 14 is {indicators['rsi_14']:.2f}.")
    if indicators.get("macd") is not None and indicators.get("macd_signal") is not None:
        evidence.append(
            f"MACD is {indicators['macd']:.4f} with signal {indicators['macd_signal']:.4f}."
        )
    if indicators.get("vwap") is not None and indicators.get("close") is not None:
        relation = "above" if indicators["close"] > indicators["vwap"] else "below"
        evidence.append(f"Close is {relation} session VWAP {indicators['vwap']:.4f}.")
    if indicators.get("relative_volume") is not None:
        evidence.append(f"Relative volume is {indicators['relative_volume']:.2f}.")
    if levels.get("support") is not None:
        evidence.append(f"Nearest support is {levels['support']:.4f}.")
    if levels.get("resistance") is not None:
        evidence.append(f"Nearest resistance is {levels['resistance']:.4f}.")
    if momentum.get("daily_pct") is not None:
        evidence.append(f"Daily momentum over 10 bars is {momentum['daily_pct']:.2f}%.")
    elif momentum.get("daily_status") != "ok":
        evidence.append(f"Daily momentum status: {momentum.get('daily_status')}.")
    if momentum.get("momentum_5m_pct") is not None:
        evidence.append(f"5-minute momentum over 12 bars is {momentum['momentum_5m_pct']:.2f}%.")
    elif momentum.get("momentum_5m_status") != "ok":
        evidence.append(f"5-minute momentum status: {momentum.get('momentum_5m_status')}.")
    for group in ("bullish", "bearish", "neutral"):
        for signal in signals.get(group) or []:
            evidence.append(signal["detail"])
    if indicators.get("sma_200") is None:
        evidence.append("SMA 200 is blank because fewer than 200 candles are available.")
    return evidence
