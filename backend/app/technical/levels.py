"""Support and resistance from confirmed swing points.

A swing is confirmed only after the following candle exists, and that candle
must already be inside the as-of history.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def support_resistance(frame: pd.DataFrame, lookback: int = 40, cluster_pct: float = 0.006) -> dict[str, Any]:
    if len(frame) < 5:
        return {"support": None, "resistance": None, "supports": [], "resistances": []}

    window = frame.tail(lookback).reset_index(drop=True)
    swing_lows: list[float] = []
    swing_highs: list[float] = []
    for index in range(1, len(window) - 1):
        low = float(window.loc[index, "low"])
        high = float(window.loc[index, "high"])
        if low <= float(window.loc[index - 1, "low"]) and low <= float(window.loc[index + 1, "low"]):
            swing_lows.append(low)
        if high >= float(window.loc[index - 1, "high"]) and high >= float(window.loc[index + 1, "high"]):
            swing_highs.append(high)

    close = float(window.loc[len(window) - 1, "close"])
    supports = _cluster([level for level in swing_lows if level <= close], cluster_pct)
    resistances = _cluster([level for level in swing_highs if level >= close], cluster_pct)
    if not supports:
        supports = [float(window["low"].min())]
    if not resistances:
        resistances = [float(window["high"].max())]
    nearest_support = max(level for level in supports if level <= close) if any(level <= close for level in supports) else min(supports)
    nearest_resistance = (
        min(level for level in resistances if level >= close) if any(level >= close for level in resistances) else max(resistances)
    )
    return {
        "support": nearest_support,
        "resistance": nearest_resistance,
        "supports": supports[-5:],
        "resistances": resistances[:5],
    }


def _cluster(levels: list[float], cluster_pct: float) -> list[float]:
    if not levels:
        return []
    ordered = sorted(levels)
    clusters: list[list[float]] = [[ordered[0]]]
    for level in ordered[1:]:
        anchor = clusters[-1][-1]
        if anchor == 0 or abs(level - anchor) / abs(anchor) <= cluster_pct:
            clusters[-1].append(level)
        else:
            clusters.append([level])
    return [sum(group) / len(group) for group in clusters]
