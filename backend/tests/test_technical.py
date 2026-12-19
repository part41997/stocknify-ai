"""Unit tests for the technical analysis engine using known OHLCV samples."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from app.technical.candles import apply_as_of, candles_to_frame, validate_history
from app.technical.engine import TechnicalAnalysisEngine
from app.technical.indicators import (
    add_indicators,
    atr,
    ema,
    macd,
    relative_volume,
    rsi,
    session_vwap,
    sma,
    volume_moving_average,
)
from app.technical.levels import support_resistance
from app.technical.score import technical_score
from app.technical.signals import detect_signals

UTC = timezone.utc
ENGINE = TechnicalAnalysisEngine()


def _ts(day: int, hour: int = 10, minute: int = 0) -> datetime:
    return datetime(2026, 1, 1, hour, minute, tzinfo=UTC) + timedelta(days=day)


def make_daily(closes: list[float], *, start: datetime | None = None, volume: float = 1000.0) -> list[dict]:
    origin = start or datetime(2025, 1, 1, 10, 0, tzinfo=UTC)
    rows = []
    for index, close in enumerate(closes):
        open_ = close - 0.4
        rows.append(
            {
                "timestamp": origin + timedelta(days=index),
                "open": open_,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": volume + index,
            }
        )
    return rows


def make_intraday_sessions() -> list[dict]:
    rows = []
    session_one = datetime(2026, 12, 17, 3, 45, tzinfo=UTC)  # 09:15 IST
    rows.extend(
        [
            {
                "timestamp": session_one,
                "open": 10.0,
                "high": 11.0,
                "low": 9.0,
                "close": 10.0,
                "volume": 100.0,
            },
            {
                "timestamp": session_one + timedelta(minutes=5),
                "open": 10.0,
                "high": 13.0,
                "low": 11.0,
                "close": 12.0,
                "volume": 300.0,
            },
        ]
    )
    session_two = datetime(2026, 12, 18, 3, 45, tzinfo=UTC)
    rows.append(
        {
            "timestamp": session_two,
            "open": 20.0,
            "high": 21.0,
            "low": 19.0,
            "close": 20.0,
            "volume": 50.0,
        }
    )
    return rows


def rising_closes(count: int, start: float = 100.0, step: float = 0.8) -> list[float]:
    return [start + index * step for index in range(count)]


def falling_closes(count: int, start: float = 200.0, step: float = 0.8) -> list[float]:
    return [start - index * step for index in range(count)]


def reference_rsi(closes: list[float], period: int = 14) -> float:
    gains = []
    losses = []
    for index in range(1, len(closes)):
        change = closes[index] - closes[index - 1]
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for index in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[index]) / period
        avg_loss = (avg_loss * (period - 1) + losses[index]) / period
    if avg_gain == 0 and avg_loss == 0:
        return 50.0
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def test_sma_matches_known_window() -> None:
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    values = sma(series, 3)
    assert pd.isna(values.iloc[1])
    assert values.iloc[2] == pytest.approx(2.0)
    assert values.iloc[-1] == pytest.approx(5.0)


def test_ema_matches_hand_calculation() -> None:
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    values = ema(series, 3)
    # pandas ewm(span=3, adjust=False) seeds with the first value, then applies alpha=0.5
    assert values.iloc[2] == pytest.approx(2.25)
    assert values.iloc[3] == pytest.approx(3.125)
    assert values.iloc[4] == pytest.approx(4.0625)


def test_rsi_matches_wilder_reference_on_sample_closes() -> None:
    closes = [
        44.34,
        44.09,
        44.15,
        43.61,
        44.33,
        44.83,
        45.10,
        45.42,
        45.84,
        46.08,
        45.89,
        46.03,
        45.61,
        46.28,
        46.28,
        46.00,
        46.03,
        46.41,
        46.22,
        45.64,
    ]
    computed = rsi(pd.Series(closes), 14).iloc[-1]
    assert computed == pytest.approx(reference_rsi(closes, 14), rel=1e-9)
    assert 0 <= computed <= 100


def test_macd_histogram_is_macd_minus_signal() -> None:
    close = pd.Series(rising_closes(80))
    frame = macd(close)
    last = frame.dropna().iloc[-1]
    assert last["macd_hist"] == pytest.approx(last["macd"] - last["macd_signal"])


def test_session_vwap_uses_current_session_only() -> None:
    frame = candles_to_frame(make_intraday_sessions())
    values = session_vwap(frame)
    # Session 1: typical prices 10 and 12 with volumes 100 and 300 -> 11.5
    assert values.iloc[0] == pytest.approx(10.0)
    assert values.iloc[1] == pytest.approx(11.5)
    # Session 2 resets; typical price of the first bar is 20
    assert values.iloc[2] == pytest.approx(20.0)


def test_atr_and_volume_metrics_are_positive() -> None:
    frame = candles_to_frame(make_daily(rising_closes(40)))
    atr_values = atr(frame["high"], frame["low"], frame["close"], 14)
    volume_ma = volume_moving_average(frame["volume"], 20)
    rel = relative_volume(frame["volume"], 20)
    assert atr_values.iloc[-1] > 0
    assert volume_ma.iloc[-1] > 0
    assert rel.iloc[-1] > 0


def test_missing_ohlc_rows_are_dropped_without_fabrication() -> None:
    rows = make_daily(rising_closes(10))
    rows[3]["close"] = None
    rows[4]["high"] = None
    frame = candles_to_frame(rows)
    assert len(frame) == 8
    assert frame["close"].isna().sum() == 0


def test_insufficient_history_is_reported() -> None:
    report = ENGINE.analyse(make_daily(rising_closes(20)), symbol="TCS", interval="1d")
    history = validate_history(candles_to_frame(make_daily(rising_closes(20))), "1d")
    assert history["sufficient"] is False
    assert report["status"] == "insufficient_history"
    assert report["technical_score"] is None
    assert report["indicators"] == {}
    assert "Need at least 50" in report["supporting_evidence"][0]


def test_as_of_cutoff_prevents_future_leakage() -> None:
    history = make_daily(rising_closes(80))
    as_of = history[-1]["timestamp"]
    baseline = ENGINE.analyse(history, symbol="INFY", interval="1d", as_of=as_of)
    future = history + make_daily([400.0, 410.0, 420.0], start=as_of + timedelta(days=1), volume=9000)
    leaked = ENGINE.analyse(future, symbol="INFY", interval="1d", as_of=as_of)
    assert baseline["indicators"] == leaked["indicators"]
    assert baseline["technical_score"] == leaked["technical_score"]
    truncated = apply_as_of(candles_to_frame(future), as_of)
    assert truncated["timestamp"].max() == pd.Timestamp(as_of)


def test_engine_returns_required_output_fields() -> None:
    daily = make_daily(rising_closes(220))
    five = make_daily(rising_closes(40, start=50.0, step=0.1), volume=500)
    report = ENGINE.analyse(
        daily,
        symbol="RELIANCE",
        interval="1d",
        daily_candles=daily,
        five_minute_candles=five,
    )
    assert report["status"] == "ok"
    for key in (
        "rsi_14",
        "macd",
        "macd_signal",
        "ema_9",
        "ema_20",
        "ema_50",
        "sma_50",
        "sma_200",
        "vwap",
        "atr_14",
        "volume_ma",
        "relative_volume",
    ):
        assert report["indicators"][key] is not None
    assert report["momentum"]["daily_pct"] is not None
    assert report["momentum"]["momentum_5m_pct"] is not None
    assert 0 <= report["technical_score"] <= 100
    assert report["supporting_evidence"]
    assert "bullish_signals" in report
    assert "bearish_signals" in report
    assert "neutral_signals" in report
    assert report["levels"]["support"] is not None or report["levels"]["resistance"] is not None


def test_sma_200_stays_blank_when_history_is_short() -> None:
    report = ENGINE.analyse(make_daily(rising_closes(80)), symbol="SBIN", interval="1d")
    assert report["status"] == "ok"
    assert report["indicators"]["sma_50"] is not None
    assert report["indicators"]["sma_200"] is None
    assert any("SMA 200 is blank" in item for item in report["supporting_evidence"])


def test_intraday_intervals_are_supported() -> None:
    candles = make_daily(rising_closes(60), volume=800)
    for interval in ("5m", "15m"):
        report = ENGINE.analyse(candles, symbol="HDFCBANK", interval=interval, five_minute_candles=candles)
        assert report["status"] == "ok"
        assert report["interval"] == interval
        assert report["indicators"]["vwap"] is not None


def test_bullish_and_bearish_crossovers() -> None:
    frame = pd.DataFrame(
        {
            "open": [10.0, 10.2],
            "close": [10.1, 10.4],
            "ema_9": [9.5, 10.6],
            "ema_20": [10.0, 10.1],
            "ema_50": [10.0, 10.0],
            "macd": [-0.2, 0.3],
            "macd_signal": [0.0, 0.1],
            "sma_50": [10.0, 10.0],
            "sma_200": [pd.NA, pd.NA],
            "vwap": [10.0, 10.2],
            "relative_volume": [1.0, 1.1],
            "rsi_14": [48.0, 52.0],
        }
    )
    bullish = detect_signals(frame)
    assert any("bullish crossover" in item["name"].lower() for item in bullish["bullish"])

    frame.loc[0, "ema_9"] = 10.4
    frame.loc[1, "ema_9"] = 9.4
    frame.loc[0, "macd"] = 0.3
    frame.loc[1, "macd"] = -0.4
    bearish = detect_signals(frame)
    assert any("bearish crossover" in item["name"].lower() for item in bearish["bearish"])


def test_volume_breakout_and_rsi_extremes() -> None:
    breakout = pd.DataFrame(
        {
            "open": [10.0, 10.0],
            "close": [10.1, 11.0],
            "ema_9": [10.0, 10.2],
            "ema_20": [10.0, 10.1],
            "ema_50": [10.0, 10.0],
            "macd": [0.1, 0.2],
            "macd_signal": [0.1, 0.15],
            "sma_50": [10.0, 10.0],
            "sma_200": [10.0, 10.0],
            "vwap": [10.0, 10.4],
            "relative_volume": [1.0, 2.5],
            "rsi_14": [55.0, 74.0],
        }
    )
    signals = detect_signals(breakout)
    assert any(item["name"] == "Bullish volume breakout" for item in signals["bullish"])
    assert any(item["name"] == "RSI overbought" for item in signals["bearish"])

    oversold = breakout.copy()
    oversold.loc[1, "rsi_14"] = 24.0
    oversold.loc[1, "close"] = 9.5
    oversold.loc[1, "relative_volume"] = 2.4
    signals = detect_signals(oversold)
    assert any(item["name"] == "RSI oversold" for item in signals["bullish"])
    assert any(item["name"] == "Bearish volume breakout" for item in signals["bearish"])


def test_support_resistance_uses_confirmed_swings() -> None:
    rows = []
    closes = [10, 11, 10, 12, 11, 13, 12, 11, 12]
    for index, close in enumerate(closes):
        rows.append(
            {
                "timestamp": _ts(index),
                "open": close,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
                "volume": 1000,
            }
        )
    levels = support_resistance(candles_to_frame(rows), lookback=20)
    assert levels["support"] is not None
    assert levels["resistance"] is not None
    assert levels["support"] <= rows[-1]["close"]
    assert levels["resistance"] >= rows[-1]["close"] or levels["resistance"] >= levels["support"]


def test_technical_score_stays_within_bounds() -> None:
    high = technical_score(
        {
            "rsi_14": 62.0,
            "macd_hist": 1.2,
            "close": 120.0,
            "open": 118.0,
            "ema_20": 110.0,
            "ema_50": 100.0,
            "sma_50": 105.0,
            "sma_200": 90.0,
            "vwap": 115.0,
            "relative_volume": 2.4,
        },
        {"bullish": [{"name": "a"}, {"name": "b"}, {"name": "c"}], "bearish": []},
        {"daily_pct": 3.2, "momentum_5m_pct": 0.8},
    )
    low = technical_score(
        {
            "rsi_14": 28.0,
            "macd_hist": -1.4,
            "close": 80.0,
            "open": 82.0,
            "ema_20": 90.0,
            "ema_50": 95.0,
            "sma_50": 92.0,
            "sma_200": 100.0,
            "vwap": 83.0,
            "relative_volume": 2.2,
        },
        {"bullish": [], "bearish": [{"name": "a"}, {"name": "b"}, {"name": "c"}]},
        {"daily_pct": -4.0, "momentum_5m_pct": -1.1},
    )
    assert 0 <= high["score"] <= 100
    assert 0 <= low["score"] <= 100
    assert high["score"] > low["score"]


def test_add_indicators_does_not_use_future_rows() -> None:
    frame = candles_to_frame(make_daily(rising_closes(60)))
    first = add_indicators(frame.iloc[:50].copy())
    second = add_indicators(frame.copy())
    assert first["rsi_14"].iloc[-1] == pytest.approx(second["rsi_14"].iloc[49])
    assert first["ema_20"].iloc[-1] == pytest.approx(second["ema_20"].iloc[49])
    assert first["vwap"].iloc[-1] == pytest.approx(second["vwap"].iloc[49])
