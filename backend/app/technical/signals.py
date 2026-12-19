"""Crossover, volume, and oscillator signal detection on the latest closed bar."""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.technical.indicators import last_number

OVERBOUGHT = 70.0
OVERSOLD = 30.0
VOLUME_BREAKOUT = 2.0


def detect_signals(frame: pd.DataFrame) -> dict[str, list[dict[str, Any]]]:
    bullish: list[dict[str, Any]] = []
    bearish: list[dict[str, Any]] = []
    neutral: list[dict[str, Any]] = []
    if len(frame) < 2:
        return {"bullish": bullish, "bearish": bearish, "neutral": neutral}

    _crossover(frame, "ema_9", "ema_20", "EMA 9/20", bullish, bearish)
    _crossover(frame, "ema_20", "ema_50", "EMA 20/50", bullish, bearish)
    _crossover(frame, "macd", "macd_signal", "MACD", bullish, bearish)
    _crossover(frame, "close", "sma_50", "Price/SMA 50", bullish, bearish)
    _crossover(frame, "close", "sma_200", "Price/SMA 200", bullish, bearish)
    _crossover(frame, "close", "vwap", "Price/VWAP", bullish, bearish)
    _volume_breakout(frame, bullish, bearish)
    _rsi_condition(frame, bullish, bearish, neutral)
    _trend_state(frame, bullish, bearish, neutral)
    return {"bullish": bullish, "bearish": bearish, "neutral": neutral}


def _crossover(
    frame: pd.DataFrame,
    fast_name: str,
    slow_name: str,
    label: str,
    bullish: list[dict[str, Any]],
    bearish: list[dict[str, Any]],
) -> None:
    previous_fast = frame[fast_name].iloc[-2]
    previous_slow = frame[slow_name].iloc[-2]
    current_fast = frame[fast_name].iloc[-1]
    current_slow = frame[slow_name].iloc[-1]
    if pd.isna(previous_fast) or pd.isna(previous_slow) or pd.isna(current_fast) or pd.isna(current_slow):
        return
    if previous_fast <= previous_slow and current_fast > current_slow:
        bullish.append(
            {
                "name": f"{label} bullish crossover",
                "detail": f"{fast_name} crossed above {slow_name}",
                "values": {fast_name: float(current_fast), slow_name: float(current_slow)},
            }
        )
    elif previous_fast >= previous_slow and current_fast < current_slow:
        bearish.append(
            {
                "name": f"{label} bearish crossover",
                "detail": f"{fast_name} crossed below {slow_name}",
                "values": {fast_name: float(current_fast), slow_name: float(current_slow)},
            }
        )


def _volume_breakout(
    frame: pd.DataFrame,
    bullish: list[dict[str, Any]],
    bearish: list[dict[str, Any]],
) -> None:
    relative = last_number(frame["relative_volume"])
    if relative is None or relative < VOLUME_BREAKOUT:
        return
    close = float(frame["close"].iloc[-1])
    open_ = float(frame["open"].iloc[-1])
    payload = {
        "name": "Volume breakout",
        "detail": f"Relative volume {relative:.2f} is at least {VOLUME_BREAKOUT:.1f}x the volume average",
        "values": {"relative_volume": relative, "close": close, "open": open_},
    }
    if close > open_:
        bullish.append({**payload, "name": "Bullish volume breakout"})
    elif close < open_:
        bearish.append({**payload, "name": "Bearish volume breakout"})


def _rsi_condition(
    frame: pd.DataFrame,
    bullish: list[dict[str, Any]],
    bearish: list[dict[str, Any]],
    neutral: list[dict[str, Any]],
) -> None:
    value = last_number(frame["rsi_14"])
    if value is None:
        return
    if value >= OVERBOUGHT:
        bearish.append(
            {
                "name": "RSI overbought",
                "detail": f"RSI 14 is {value:.2f}, at or above {OVERBOUGHT:.0f}",
                "values": {"rsi_14": value},
            }
        )
    elif value <= OVERSOLD:
        bullish.append(
            {
                "name": "RSI oversold",
                "detail": f"RSI 14 is {value:.2f}, at or below {OVERSOLD:.0f}",
                "values": {"rsi_14": value},
            }
        )
    else:
        neutral.append(
            {
                "name": "RSI neutral",
                "detail": f"RSI 14 is {value:.2f}, between {OVERSOLD:.0f} and {OVERBOUGHT:.0f}",
                "values": {"rsi_14": value},
            }
        )


def _trend_state(
    frame: pd.DataFrame,
    bullish: list[dict[str, Any]],
    bearish: list[dict[str, Any]],
    neutral: list[dict[str, Any]],
) -> None:
    close = last_number(frame["close"])
    ema_20 = last_number(frame["ema_20"])
    ema_50 = last_number(frame["ema_50"])
    if close is None or ema_20 is None or ema_50 is None:
        return
    if close > ema_20 > ema_50:
        bullish.append(
            {
                "name": "Bullish EMA alignment",
                "detail": "Close is above EMA 20 and EMA 20 is above EMA 50",
                "values": {"close": close, "ema_20": ema_20, "ema_50": ema_50},
            }
        )
    elif close < ema_20 < ema_50:
        bearish.append(
            {
                "name": "Bearish EMA alignment",
                "detail": "Close is below EMA 20 and EMA 20 is below EMA 50",
                "values": {"close": close, "ema_20": ema_20, "ema_50": ema_50},
            }
        )
    else:
        neutral.append(
            {
                "name": "Mixed EMA alignment",
                "detail": "EMA 20 and EMA 50 are not aligned with price",
                "values": {"close": close, "ema_20": ema_20, "ema_50": ema_50},
            }
        )
