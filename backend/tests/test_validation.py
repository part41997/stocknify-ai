"""Horizon-aware validation, leakage embargo, and performance metrics."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from app.ml.splits import chronological_split, walk_forward_windows
from app.ml.validation import (
    detect_deterioration,
    evaluate_prediction,
    horizon_finished,
    period_reports,
    summarize_evaluations,
)
from app.scheduler.calendar import add_trading_sessions

IST = ZoneInfo("Asia/Kolkata")


def _daily(day: str, open_: float, close: float) -> dict:
    return {
        "timestamp": f"{day}T00:00:00+05:30",
        "trade_date": day,
        "open": open_,
        "close": close,
        "adjusted_close": close,
    }


def test_intraday_prediction_is_not_evaluated_before_close() -> None:
    prediction = {
        "id": "p1",
        "symbol": "RELIANCE",
        "horizon": "intraday",
        "status": "ok",
        "direction": "UP",
        "up_probability": 0.6,
        "down_probability": 0.2,
        "neutral_probability": 0.2,
        "as_of": "2026-12-18T00:00:00+05:30",
        "predicted_at": "2026-12-18T10:00:00+05:30",
    }
    before_close = datetime(2026, 12, 18, 14, 0, tzinfo=IST)
    assert horizon_finished(prediction, before_close) is False
    result = evaluate_prediction(prediction, [_daily("2026-12-18", 100, 102)], now=before_close)
    assert result["status"] == "pending"
    assert result["reason"] == "horizon_incomplete"


def test_intraday_evaluation_after_close_uses_session_return() -> None:
    prediction = {
        "id": "p2",
        "symbol": "RELIANCE",
        "horizon": "intraday",
        "status": "ok",
        "direction": "UP",
        "up_probability": 0.7,
        "down_probability": 0.2,
        "neutral_probability": 0.1,
        "as_of": "2026-12-18T00:00:00+05:30",
        "predicted_at": "2026-12-18T10:00:00+05:30",
        "model_version": "v1",
    }
    after_close = datetime(2026, 12, 18, 16, 0, tzinfo=IST)
    result = evaluate_prediction(
        prediction,
        [_daily("2026-12-17", 99, 100), _daily("2026-12-18", 100, 102)],
        now=after_close,
    )
    assert result["status"] == "evaluated"
    assert result["actual_direction"] == "UP"
    assert result["was_correct"] is True
    assert result["strategy_return"] < result["actual_return"]
    assert result["retrained"] is False


def test_swing_prediction_waits_five_trading_sessions() -> None:
    prediction = {
        "id": "p3",
        "symbol": "RELIANCE",
        "horizon": "swing",
        "status": "ok",
        "direction": "UP",
        "up_probability": 0.55,
        "down_probability": 0.25,
        "neutral_probability": 0.20,
        "as_of": "2026-12-11T00:00:00+05:30",
        "predicted_at": "2026-12-11T16:00:00+05:30",
    }
    target = add_trading_sessions(datetime(2026, 12, 11).date(), 5)
    assert str(target) == "2026-12-18"
    too_early = datetime(2026, 12, 17, 16, 0, tzinfo=IST)
    assert horizon_finished(prediction, too_early) is False
    candles = [_daily(f"2026-12-{day:02d}", 100 + day, 101 + day) for day in range(11, 19)]
    ready = evaluate_prediction(prediction, candles, now=datetime(2026, 12, 18, 16, 0, tzinfo=IST))
    assert ready["status"] == "evaluated"
    missing = evaluate_prediction(prediction, candles[:-1], now=datetime(2026, 12, 18, 16, 0, tzinfo=IST))
    assert missing["status"] == "insufficient_data"


def test_summary_tracks_class_metrics_calibration_and_baselines() -> None:
    rows = [
        {
            "status": "evaluated",
            "symbol": "RELIANCE",
            "sector": "Energy",
            "market_condition": "uptrend",
            "model_version": "v1",
            "predicted_direction": "UP",
            "actual_direction": "UP",
            "was_correct": True,
            "up_probability": 0.7,
            "down_probability": 0.2,
            "neutral_probability": 0.1,
            "probabilities": [0.2, 0.1, 0.7],
            "strategy_return": 0.01,
            "buy_hold_return": 0.008,
            "momentum_return": 0.004,
            "evaluated_at": "2026-12-18T16:00:00+05:30",
        },
        {
            "status": "evaluated",
            "symbol": "TCS",
            "sector": "IT",
            "market_condition": "range",
            "model_version": "v1",
            "predicted_direction": "DOWN",
            "actual_direction": "UP",
            "was_correct": False,
            "up_probability": 0.2,
            "down_probability": 0.6,
            "neutral_probability": 0.2,
            "probabilities": [0.6, 0.2, 0.2],
            "strategy_return": -0.01,
            "buy_hold_return": 0.005,
            "momentum_return": -0.002,
            "evaluated_at": "2026-12-18T16:05:00+05:30",
        },
        {"status": "insufficient_data", "symbol": "INFY"},
    ]
    summary = summarize_evaluations(rows, total_predictions=3)
    assert summary["evaluated"] == 2
    assert summary["coverage"] == 2 / 3
    assert summary["overall_accuracy"] == 0.5
    assert summary["class_accuracy"]["UP"] == 1.0
    assert summary["class_accuracy"]["DOWN"] == 0.0
    assert summary["brier"] is not None
    assert summary["calibration"]
    assert summary["strategy"]["buy_hold_return"] != summary["strategy"]["net_return"]
    assert "RELIANCE" in summary["by_stock"]
    assert "Energy" in summary["by_sector"]
    assert "uptrend" in summary["by_market_condition"]
    weekly = period_reports(rows, "weekly")
    monthly = period_reports(rows, "monthly")
    assert weekly and monthly


def test_deterioration_requires_history_and_does_not_retrain() -> None:
    rows = []
    for index in range(20):
        rows.append(
            {
                "status": "evaluated",
                "predicted_direction": "UP",
                "actual_direction": "UP" if index < 10 else "DOWN",
                "was_correct": index < 10,
                "up_probability": 0.7,
                "down_probability": 0.2,
                "neutral_probability": 0.1,
                "probabilities": [0.2, 0.1, 0.7],
                "evaluated_at": f"2026-12-{index + 1:02d}T16:00:00+05:30",
            }
        )
    result = detect_deterioration(rows)
    assert result["deteriorated"] is True
    assert result["retrain_recommended"] is False


def test_swing_split_embargo_prevents_overlapping_future_labels() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=40, freq="D"),
            "target_id": [0, 1, 2, 1] * 10,
        }
    )
    split = chronological_split(frame, embargo=5)
    assert len(split.train) == int(40 * 0.70) - 5
    windows = walk_forward_windows(frame, min_train=20, test_size=5, step=5, embargo=5)
    train, test = windows[0]
    assert train["timestamp"].max() < test["timestamp"].min()
    assert (test["timestamp"].min() - train["timestamp"].max()).days >= 5
