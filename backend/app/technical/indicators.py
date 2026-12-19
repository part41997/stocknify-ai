"""Causal pandas/numpy indicator calculations.

Every series uses only the current bar and earlier bars. Rolling windows are
never centred, and VWAP resets at each Asia/Kolkata session.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

VOLUME_MA_PERIOD = 20


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def wilder_rma(series: pd.Series, period: int) -> pd.Series:
    values = series.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) < period:
        return pd.Series(out, index=series.index)
    seed = values[:period]
    if np.isnan(seed).any():
        first_valid = _first_complete_window(values, period)
        if first_valid is None:
            return pd.Series(out, index=series.index)
        start = first_valid
    else:
        start = period - 1
    out[start] = float(np.mean(values[start - period + 1 : start + 1]))
    for index in range(start + 1, len(values)):
        current = values[index]
        previous = out[index - 1]
        if np.isnan(current) or np.isnan(previous):
            out[index] = np.nan
            continue
        out[index] = (previous * (period - 1) + current) / period
    return pd.Series(out, index=series.index)


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = wilder_rma(gain, period)
    avg_loss = wilder_rma(loss, period)
    result = pd.Series(np.nan, index=close.index, dtype=float)
    both_zero = (avg_gain == 0) & (avg_loss == 0)
    loss_zero = (avg_loss == 0) & (avg_gain > 0)
    gain_zero = (avg_gain == 0) & (avg_loss > 0)
    valid = avg_gain.notna() & avg_loss.notna() & (avg_loss > 0)
    rs = avg_gain[valid] / avg_loss[valid]
    result.loc[valid] = 100.0 - (100.0 / (1.0 + rs))
    result.loc[loss_zero] = 100.0
    result.loc[gain_zero] = 0.0
    result.loc[both_zero] = 50.0
    return result


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "macd_signal": signal_line, "macd_hist": histogram})


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    previous_close = close.shift(1)
    ranges = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    return wilder_rma(true_range(high, low, close), period)


def session_vwap(frame: pd.DataFrame) -> pd.Series:
    """Volume-weighted average price using only the current IST session."""

    typical = (frame["high"] + frame["low"] + frame["close"]) / 3.0
    volume = frame["volume"].fillna(0.0).clip(lower=0.0)
    weighted = typical * volume
    grouped = frame["trade_date"]
    cumulative_weighted = weighted.groupby(grouped).cumsum()
    cumulative_volume = volume.groupby(grouped).cumsum()
    vwap = cumulative_weighted / cumulative_volume.replace(0.0, np.nan)
    return vwap


def volume_moving_average(volume: pd.Series, period: int = VOLUME_MA_PERIOD) -> pd.Series:
    return sma(volume, period)


def relative_volume(volume: pd.Series, period: int = VOLUME_MA_PERIOD) -> pd.Series:
    average = volume_moving_average(volume, period)
    return volume / average.replace(0.0, np.nan)


def price_momentum(close: pd.Series, lookback: int) -> pd.Series:
    previous = close.shift(lookback)
    return (close / previous - 1.0) * 100.0


def add_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    enriched = frame.copy()
    close = enriched["close"]
    enriched["rsi_14"] = rsi(close, 14)
    macd_frame = macd(close, 12, 26, 9)
    enriched["macd"] = macd_frame["macd"]
    enriched["macd_signal"] = macd_frame["macd_signal"]
    enriched["macd_hist"] = macd_frame["macd_hist"]
    enriched["ema_9"] = ema(close, 9)
    enriched["ema_20"] = ema(close, 20)
    enriched["ema_50"] = ema(close, 50)
    enriched["sma_50"] = sma(close, 50)
    enriched["sma_200"] = sma(close, 200)
    enriched["vwap"] = session_vwap(enriched)
    enriched["atr_14"] = atr(enriched["high"], enriched["low"], close, 14)
    enriched["volume_ma"] = volume_moving_average(enriched["volume"], VOLUME_MA_PERIOD)
    enriched["relative_volume"] = relative_volume(enriched["volume"], VOLUME_MA_PERIOD)
    return enriched


def last_number(series: pd.Series) -> float | None:
    if series.empty:
        return None
    value = series.iloc[-1]
    if pd.isna(value):
        return None
    return float(value)


def _first_complete_window(values: np.ndarray, period: int) -> int | None:
    for end in range(period - 1, len(values)):
        window = values[end - period + 1 : end + 1]
        if not np.isnan(window).any():
            return end
    return None
