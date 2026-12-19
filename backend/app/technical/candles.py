"""OHLCV preparation with missing-value handling and as-of cutoffs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc
REQUIRED_COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")
SUPPORTED_INTERVALS = {"1d", "15m", "5m"}
MIN_CANDLES = {
    "1d": 50,
    "15m": 50,
    "5m": 50,
}


class CandleValidationError(ValueError):
    """Raised when the candle set cannot be analysed."""


def candles_to_frame(rows: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    frame = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame(columns=[*REQUIRED_COLUMNS, "trade_date"])
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise CandleValidationError(f"Missing OHLCV columns: {', '.join(missing)}")

    prepared = frame.loc[:, list(REQUIRED_COLUMNS)].copy()
    prepared["timestamp"] = pd.to_datetime(prepared["timestamp"], utc=True)
    for column in ("open", "high", "low", "close", "volume"):
        prepared[column] = pd.to_numeric(prepared[column], errors="coerce")
    prepared = prepared.dropna(subset=["timestamp", "open", "high", "low", "close"])
    prepared = prepared[prepared["high"] >= prepared["low"]]
    prepared = prepared.sort_values("timestamp").drop_duplicates(subset=["timestamp"], keep="last")
    prepared["trade_date"] = prepared["timestamp"].dt.tz_convert(IST).dt.date
    prepared = prepared.reset_index(drop=True)
    return prepared


def apply_as_of(frame: pd.DataFrame, as_of: datetime | None) -> pd.DataFrame:
    """Keep only candles at or before as_of so later bars cannot leak into the snapshot."""

    if frame.empty or as_of is None:
        return frame
    cutoff = pd.Timestamp(as_of)
    if cutoff.tzinfo is None:
        cutoff = cutoff.tz_localize(UTC)
    else:
        cutoff = cutoff.tz_convert(UTC)
    return frame.loc[frame["timestamp"] <= cutoff].reset_index(drop=True)


def validate_history(frame: pd.DataFrame, interval: str) -> dict[str, Any]:
    if interval not in SUPPORTED_INTERVALS:
        raise CandleValidationError(f"Unsupported interval: {interval}")
    required = MIN_CANDLES[interval]
    available = int(len(frame))
    missing_volume = int(frame["volume"].isna().sum()) if available else 0
    return {
        "interval": interval,
        "available_candles": available,
        "required_candles": required,
        "sufficient": available >= required,
        "missing_volume_candles": missing_volume,
        "first_timestamp": frame["timestamp"].iloc[0].isoformat() if available else None,
        "last_timestamp": frame["timestamp"].iloc[-1].isoformat() if available else None,
    }
