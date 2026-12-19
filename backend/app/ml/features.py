"""Leakage-safe feature engineering for intraday and swing models."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

from app.technical.candles import candles_to_frame
from app.technical.indicators import add_indicators

INTRADAY_FEATURES = [
    "previous_close",
    "open",
    "return_1d",
    "return_5d",
    "rsi_14",
    "macd",
    "ema_9",
    "ema_20",
    "vwap_gap",
    "volume_ratio",
    "atr_14",
    "nifty_return",
    "sector_return",
    "news_sentiment",
    "social_sentiment",
]
SWING_FEATURES = [
    "return_20d",
    "return_50d",
    "rsi_14",
    "macd",
    "ema_20",
    "ema_50",
    "sma_200",
    "volatility",
    "revenue_growth",
    "profit_growth",
    "news_sentiment",
    "corporate_event",
    "nifty_trend",
    "sector_trend",
]
INTRADAY_REQUIRED = [
    "previous_close",
    "open",
    "return_1d",
    "rsi_14",
    "macd",
    "ema_9",
    "ema_20",
    "volume_ratio",
    "atr_14",
    "nifty_return",
]
SWING_REQUIRED = [
    "return_20d",
    "return_50d",
    "rsi_14",
    "macd",
    "ema_20",
    "ema_50",
    "sma_200",
    "volatility",
    "nifty_trend",
]
SECTOR_INDEX = {
    "energy": "NIFTYENERGY",
    "oil & gas": "NIFTYENERGY",
    "information technology": "NIFTYIT",
    "technology": "NIFTYIT",
    "financial services": "NIFTYBANK",
    "banking": "NIFTYBANK",
    "automobile": "NIFTYAUTO",
    "auto": "NIFTYAUTO",
    "healthcare": "NIFTYPHARMA",
    "pharmaceuticals": "NIFTYPHARMA",
    "consumer defensive": "NIFTYFMCG",
    "fmcg": "NIFTYFMCG",
    "basic materials": "NIFTYMETAL",
    "metals": "NIFTYMETAL",
    "real estate": "NIFTYREALTY",
    "industrials": "NIFTYINFRA",
}


def sector_index_code(sector: str | None) -> str:
    if not sector:
        return "NIFTY50"
    return SECTOR_INDEX.get(sector.strip().lower(), "NIFTY50")


def prepare_price_frame(candles: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    frame = candles_to_frame(candles)
    if isinstance(candles, pd.DataFrame) and "adjusted_close" in candles.columns:
        adjusted = candles_to_frame(candles)
        extra = candles.copy()
        extra["timestamp"] = pd.to_datetime(extra["timestamp"], utc=True)
        extra = extra.sort_values("timestamp").drop_duplicates("timestamp", keep="last")
        frame = frame.merge(extra[["timestamp", "adjusted_close"]], on="timestamp", how="left")
    elif isinstance(candles, list):
        lookup = {
            pd.Timestamp(row["timestamp"]).tz_convert("UTC")
            if pd.Timestamp(row["timestamp"]).tzinfo
            else pd.Timestamp(row["timestamp"], tz="UTC"): row.get("adjusted_close")
            for row in candles
            if row.get("timestamp") is not None
        }
        frame["adjusted_close"] = frame["timestamp"].map(lookup)
    if "adjusted_close" not in frame.columns:
        frame["adjusted_close"] = frame["close"]
    frame["adjusted_close"] = pd.to_numeric(frame["adjusted_close"], errors="coerce").fillna(frame["close"])
    return add_indicators(frame)


def build_intraday_dataset(
    stock_candles: list[dict[str, Any]] | pd.DataFrame,
    nifty_candles: list[dict[str, Any]] | pd.DataFrame,
    sector_candles: list[dict[str, Any]] | pd.DataFrame,
    *,
    news_sentiment: pd.Series | None = None,
    social_sentiment: pd.Series | None = None,
) -> pd.DataFrame:
    stock = prepare_price_frame(stock_candles)
    nifty = prepare_price_frame(nifty_candles)
    sector = prepare_price_frame(sector_candles)
    rows: list[dict[str, Any]] = []
    nifty_returns = _session_returns(nifty)
    sector_returns = _session_returns(sector)
    for index in range(1, len(stock)):
        previous = stock.iloc[index - 1]
        current = stock.iloc[index]
        trade_date = current["trade_date"]
        feature_row = {
            "timestamp": current["timestamp"],
            "trade_date": trade_date,
            "previous_close": float(previous["close"]),
            "open": float(current["open"]),
            "close": float(current["close"]),
            "return_1d": _pct(previous["close"], stock.iloc[index - 2]["close"] if index >= 2 else np.nan),
            "return_5d": _pct(previous["close"], stock.iloc[index - 6]["close"] if index >= 6 else np.nan),
            "rsi_14": _num(previous["rsi_14"]),
            "macd": _num(previous["macd"]),
            "ema_9": _num(previous["ema_9"]),
            "ema_20": _num(previous["ema_20"]),
            "vwap_gap": _gap(previous["close"], previous["vwap"]),
            "volume_ratio": _num(previous["relative_volume"]),
            "atr_14": _num(previous["atr_14"]),
            "nifty_return": nifty_returns.get(previous["trade_date"]),
            "sector_return": sector_returns.get(previous["trade_date"]),
            "news_sentiment": _lookup_sentiment(news_sentiment, trade_date),
            "social_sentiment": _lookup_sentiment(social_sentiment, trade_date),
        }
        rows.append(feature_row)
    return pd.DataFrame(rows)


def build_swing_dataset(
    stock_candles: list[dict[str, Any]] | pd.DataFrame,
    nifty_candles: list[dict[str, Any]] | pd.DataFrame,
    sector_candles: list[dict[str, Any]] | pd.DataFrame,
    *,
    news_sentiment: pd.Series | None = None,
    corporate_events: pd.Series | None = None,
    fundamentals: list[dict[str, Any]] | None = None,
) -> pd.DataFrame:
    stock = prepare_price_frame(stock_candles)
    nifty = prepare_price_frame(nifty_candles)
    sector = prepare_price_frame(sector_candles)
    nifty_trend = _trend_series(nifty)
    sector_trend = _trend_series(sector)
    rows: list[dict[str, Any]] = []
    for index in range(len(stock)):
        current = stock.iloc[index]
        trade_date = current["trade_date"]
        revenue_growth, profit_growth = _fundamental_growth(fundamentals or [], trade_date)
        rows.append(
            {
                "timestamp": current["timestamp"],
                "trade_date": trade_date,
                "close": float(current["close"]),
                "adjusted_close": float(current["adjusted_close"]),
                "return_20d": _pct(current["close"], stock.iloc[index - 20]["close"] if index >= 20 else np.nan),
                "return_50d": _pct(current["close"], stock.iloc[index - 50]["close"] if index >= 50 else np.nan),
                "rsi_14": _num(current["rsi_14"]),
                "macd": _num(current["macd"]),
                "ema_20": _num(current["ema_20"]),
                "ema_50": _num(current["ema_50"]),
                "sma_200": _num(current["sma_200"]),
                "volatility": _volatility(stock["close"].iloc[: index + 1]),
                "revenue_growth": revenue_growth,
                "profit_growth": profit_growth,
                "news_sentiment": _lookup_sentiment(news_sentiment, trade_date),
                "corporate_event": _lookup_sentiment(corporate_events, trade_date),
                "nifty_trend": nifty_trend.get(trade_date),
                "sector_trend": sector_trend.get(trade_date),
            }
        )
    return pd.DataFrame(rows)


def latest_complete_row(frame: pd.DataFrame, required: list[str]) -> tuple[pd.Series | None, list[str]]:
    if frame.empty:
        return None, required
    row = frame.iloc[-1]
    missing = [name for name in required if name not in row or pd.isna(row[name])]
    if missing:
        return None, missing
    return row, []


def _session_returns(frame: pd.DataFrame) -> dict[date, float]:
    values: dict[date, float] = {}
    for index in range(1, len(frame)):
        previous = frame.iloc[index - 1]["close"]
        current = frame.iloc[index]
        change = _pct(current["close"], previous)
        if change is not None:
            values[current["trade_date"]] = change
    return values


def _trend_series(frame: pd.DataFrame) -> dict[date, float]:
    values: dict[date, float] = {}
    close = frame["close"]
    ema_20 = frame["ema_20"]
    for index in range(len(frame)):
        if pd.isna(ema_20.iloc[index]) or pd.isna(close.iloc[index]) or ema_20.iloc[index] == 0:
            continue
        values[frame.iloc[index]["trade_date"]] = float(close.iloc[index] / ema_20.iloc[index] - 1.0)
    return values


def _fundamental_growth(records: list[dict[str, Any]], trade_date: date) -> tuple[float | None, float | None]:
    available = []
    for record in records:
        published = record.get("publication_date") or record.get("period_end")
        if published is None:
            continue
        published_date = published if isinstance(published, date) and not isinstance(published, datetime) else pd.Timestamp(published).date()
        if published_date <= trade_date:
            available.append(record)
    if len(available) < 2:
        return None, None
    available.sort(key=lambda item: str(item.get("period_end")))
    latest = available[-1]
    previous = available[-2]
    return _growth(latest.get("revenue"), previous.get("revenue")), _growth(latest.get("net_income"), previous.get("net_income"))


def _lookup_sentiment(series: pd.Series | None, trade_date: date) -> float | None:
    if series is None or series.empty:
        return None
    eligible = series[series.index <= trade_date]
    if eligible.empty:
        return None
    value = eligible.iloc[-1]
    return None if pd.isna(value) else float(value)


def _pct(current: Any, previous: Any) -> float | None:
    if pd.isna(current) or pd.isna(previous) or float(previous) == 0:
        return None
    return float(current) / float(previous) - 1.0


def _gap(price: Any, reference: Any) -> float | None:
    if pd.isna(price) or pd.isna(reference) or float(reference) == 0:
        return None
    return float(price) / float(reference) - 1.0


def _num(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)


def _volatility(close: pd.Series, window: int = 20) -> float | None:
    returns = close.pct_change().dropna()
    if len(returns) < window:
        return None
    return float(returns.tail(window).std())


def _growth(current: Any, previous: Any) -> float | None:
    if current is None or previous is None:
        return None
    previous_value = float(previous)
    if previous_value == 0:
        return None
    return float(current) / previous_value - 1.0
