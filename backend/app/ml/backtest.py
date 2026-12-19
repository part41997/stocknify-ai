"""Simple directional backtest with transaction costs and slippage."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.ml.labels import ID_TO_CLASS

DEFAULT_COST = 0.0010
DEFAULT_SLIPPAGE = 0.0005


def run_backtest(
    frame: pd.DataFrame,
    predicted_ids: np.ndarray,
    *,
    cost: float = DEFAULT_COST,
    slippage: float = DEFAULT_SLIPPAGE,
) -> dict[str, Any]:
    if frame.empty or len(predicted_ids) == 0:
        return {
            "trades": 0,
            "gross_return": 0.0,
            "net_return": 0.0,
            "cost_per_trade": 2 * (cost + slippage),
            "hit_rate": None,
        }

    realized = frame["target_return"].to_numpy(dtype=float)
    directions = [ID_TO_CLASS.get(int(value), "NEUTRAL") for value in predicted_ids]
    positions = np.array([1.0 if item == "UP" else -1.0 if item == "DOWN" else 0.0 for item in directions])
    traded = positions != 0
    round_trip = 2 * (cost + slippage)
    gross = positions * realized
    net = gross.copy()
    net[traded] = net[traded] - round_trip
    hits = np.sign(positions[traded]) == np.sign(realized[traded]) if traded.any() else np.array([])
    return {
        "trades": int(traded.sum()),
        "gross_return": float(np.nansum(gross)),
        "net_return": float(np.nansum(net)),
        "average_net_return": float(np.nanmean(net)) if len(net) else 0.0,
        "cost_per_trade": round_trip,
        "transaction_cost": cost,
        "slippage": slippage,
        "hit_rate": float(np.mean(hits)) if len(hits) else None,
    }
