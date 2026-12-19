"""Technical score from 0-100 using available indicator evidence only."""

from __future__ import annotations

from typing import Any


def technical_score(
    indicators: dict[str, float | None],
    signals: dict[str, list[dict[str, Any]]],
    momentum: dict[str, float | None],
) -> dict[str, Any]:
    components: list[dict[str, Any]] = []
    score = 50.0

    rsi = indicators.get("rsi_14")
    if rsi is not None:
        if rsi >= 70:
            delta = -8
            reason = "RSI is overbought"
        elif rsi <= 30:
            delta = 8
            reason = "RSI is oversold"
        elif rsi >= 55:
            delta = 6
            reason = "RSI is above the midline"
        elif rsi <= 45:
            delta = -6
            reason = "RSI is below the midline"
        else:
            delta = 0
            reason = "RSI is near the midline"
        score += delta
        components.append({"name": "rsi", "delta": delta, "reason": reason})

    macd_hist = indicators.get("macd_hist")
    if macd_hist is not None:
        delta = 8 if macd_hist > 0 else -8 if macd_hist < 0 else 0
        score += delta
        components.append(
            {
                "name": "macd",
                "delta": delta,
                "reason": "MACD histogram is positive" if macd_hist > 0 else "MACD histogram is negative",
            }
        )

    close = indicators.get("close")
    ema_20 = indicators.get("ema_20")
    ema_50 = indicators.get("ema_50")
    sma_50 = indicators.get("sma_50")
    sma_200 = indicators.get("sma_200")
    if close is not None and ema_20 is not None:
        delta = 6 if close > ema_20 else -6
        score += delta
        components.append({"name": "ema_20", "delta": delta, "reason": "Price versus EMA 20"})
    if ema_20 is not None and ema_50 is not None:
        delta = 6 if ema_20 > ema_50 else -6
        score += delta
        components.append({"name": "ema_50", "delta": delta, "reason": "EMA 20 versus EMA 50"})
    if close is not None and sma_50 is not None:
        delta = 5 if close > sma_50 else -5
        score += delta
        components.append({"name": "sma_50", "delta": delta, "reason": "Price versus SMA 50"})
    if close is not None and sma_200 is not None:
        delta = 7 if close > sma_200 else -7
        score += delta
        components.append({"name": "sma_200", "delta": delta, "reason": "Price versus SMA 200"})

    vwap = indicators.get("vwap")
    if close is not None and vwap is not None:
        delta = 4 if close > vwap else -4
        score += delta
        components.append({"name": "vwap", "delta": delta, "reason": "Price versus session VWAP"})

    daily_momentum = momentum.get("daily_pct")
    if daily_momentum is not None:
        delta = 5 if daily_momentum > 0 else -5 if daily_momentum < 0 else 0
        score += delta
        components.append({"name": "daily_momentum", "delta": delta, "reason": "Daily price momentum"})

    momentum_5m = momentum.get("momentum_5m_pct")
    if momentum_5m is not None:
        delta = 4 if momentum_5m > 0 else -4 if momentum_5m < 0 else 0
        score += delta
        components.append({"name": "momentum_5m", "delta": delta, "reason": "5-minute price momentum"})

    relative_volume = indicators.get("relative_volume")
    if relative_volume is not None and relative_volume >= 2 and close is not None:
        open_ = indicators.get("open")
        if open_ is not None:
            delta = 5 if close > open_ else -5 if close < open_ else 0
            score += delta
            components.append({"name": "volume_breakout", "delta": delta, "reason": "Volume breakout confirmation"})

    score += min(6, 2 * len(signals.get("bullish") or []))
    score -= min(6, 2 * len(signals.get("bearish") or []))
    bounded = int(max(0, min(100, round(score))))
    return {"score": bounded, "components": components}
