"""Tests for leakage-safe labels, chronological training, and prediction rejection."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.ml.backtest import run_backtest
from app.ml.features import INTRADAY_REQUIRED, build_intraday_dataset, build_swing_dataset
from app.ml.inference import predict_intraday, predict_swing
from app.ml.labels import add_intraday_labels, add_swing_labels, classify_return
from app.ml.metrics import classification_metrics
from app.ml.splits import chronological_split, walk_forward_windows
from app.ml.training import train_intraday, train_swing

UTC = timezone.utc


def make_candles(count: int, start_price: float = 100.0, seed: int = 7) -> list[dict]:
    rng = np.random.default_rng(seed)
    rows = []
    price = start_price
    origin = datetime(2025, 1, 1, 10, 0, tzinfo=UTC)
    for index in range(count):
        drift = 0.15 if (index // 20) % 2 == 0 else -0.12
        shock = float(rng.normal(drift, 1.1))
        open_ = price
        close = max(5.0, price + shock)
        high = max(open_, close) + 0.6
        low = min(open_, close) - 0.6
        rows.append(
            {
                "timestamp": origin + timedelta(days=index),
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000 + index * 100,
            }
        )
        price = close
    return rows


def test_classify_return_uses_three_classes() -> None:
    assert classify_return(0.02, 0.01) == "UP"
    assert classify_return(-0.02, 0.01) == "DOWN"
    assert classify_return(0.001, 0.01) == "NEUTRAL"


def test_intraday_features_do_not_use_same_day_close() -> None:
    stock = make_candles(80)
    nifty = make_candles(80, start_price=20000, seed=3)
    dataset = build_intraday_dataset(stock, nifty, nifty)
    mutated = [dict(row) for row in stock]
    mutated[-1]["close"] = mutated[-1]["close"] + 50
    mutated[-1]["high"] = mutated[-1]["high"] + 50
    changed = build_intraday_dataset(mutated, nifty, nifty)
    feature_cols = ["previous_close", "return_1d", "rsi_14", "macd", "ema_9", "atr_14"]
    pd.testing.assert_series_equal(
        dataset.iloc[-1][feature_cols],
        changed.iloc[-1][feature_cols],
        check_names=False,
    )
    assert dataset.iloc[-1]["open"] == stock[-1]["open"]


def test_swing_features_do_not_use_future_close() -> None:
    stock = make_candles(260)
    nifty = make_candles(260, start_price=20000, seed=4)
    dataset = build_swing_dataset(stock, nifty, nifty)
    mutated = [dict(row) for row in stock]
    mutated[-1]["close"] = mutated[-1]["close"] + 40
    mutated[-1]["adjusted_close"] = mutated[-1]["close"]
    changed = build_swing_dataset(mutated, nifty, nifty)
    cols = ["return_20d", "rsi_14", "ema_20", "sma_200"]
    pd.testing.assert_series_equal(dataset.iloc[-2][cols], changed.iloc[-2][cols], check_names=False)


def test_chronological_split_and_walk_forward_preserve_order() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=120, tz="UTC"),
            "value": range(120),
        }
    )
    split = chronological_split(frame)
    assert split.train["timestamp"].max() < split.validation["timestamp"].min()
    assert split.validation["timestamp"].max() < split.test["timestamp"].min()
    windows = walk_forward_windows(frame, min_train=80, test_size=10, step=10)
    assert windows
    for train, test in windows:
        assert train["timestamp"].max() < test["timestamp"].min()


def test_training_produces_calibrated_metrics_and_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ml.artifacts.artifacts_root", lambda: tmp_path)
    stock = make_candles(340)
    nifty = make_candles(340, start_price=21000, seed=11)
    intraday = train_intraday(build_intraday_dataset(stock, nifty, nifty), model_name="intraday_xgb")
    swing = train_swing(build_swing_dataset(stock, nifty, nifty), model_name="swing_xgb")
    assert intraday["status"] == "trained"
    assert swing["status"] == "trained"
    for result in (intraday, swing):
        metrics = result["metrics"]["xgboost"]
        for key in ("accuracy", "precision", "recall", "f1", "brier"):
            assert key in metrics
        assert "logistic_regression" in result["metrics"]
        assert "majority_baseline" in result["metrics"]
        assert result["feature_importance"]
        assert "net_return" in result["backtest"]
        assert result["backtest"]["transaction_cost"] > 0
        assert result["walk_forward"]["folds"] >= 1
        assert (tmp_path / result["model_name"] / result["version"] / "model.joblib").exists()


def test_inference_probabilities_come_from_trained_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ml.artifacts.artifacts_root", lambda: tmp_path)
    stock = make_candles(340, seed=21)
    nifty = make_candles(340, start_price=21000, seed=22)
    intraday_data = build_intraday_dataset(stock, nifty, nifty)
    swing_data = build_swing_dataset(stock, nifty, nifty)
    train_intraday(intraday_data, model_name="intraday_xgb")
    train_swing(swing_data, model_name="swing_xgb")
    now = stock[-1]["timestamp"] + timedelta(hours=2)
    intraday = predict_intraday(intraday_data, model_name="intraday_xgb", now=now)
    swing = predict_swing(swing_data, model_name="swing_xgb", now=now)
    assert intraday["status"] == "ok"
    assert swing["status"] == "ok"
    for payload in (intraday, swing):
        total = payload["up_probability"] + payload["down_probability"] + payload["neutral_probability"]
        assert total == pytest.approx(1.0, abs=1e-5)
        assert payload["direction"] in {"UP", "DOWN", "NEUTRAL"}
        assert payload["feature_snapshot"]
        assert "not guaranteed" in payload["disclaimer"]


def test_insufficient_history_returns_research_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ml.artifacts.artifacts_root", lambda: tmp_path)
    stock = make_candles(40)
    nifty = make_candles(40, start_price=21000, seed=5)
    result = train_intraday(build_intraday_dataset(stock, nifty, nifty), model_name="intraday_xgb")
    assert result["status"] == "research_only"
    prediction = predict_intraday(
        build_intraday_dataset(stock, nifty, nifty),
        model_name="intraday_xgb",
        now=stock[-1]["timestamp"],
    )
    assert prediction["status"] in {"research_only", "rejected"}
    assert "up_probability" not in prediction


def test_stale_and_incomplete_predictions_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ml.artifacts.artifacts_root", lambda: tmp_path)
    stock = make_candles(340, seed=31)
    nifty = make_candles(340, start_price=21000, seed=32)
    dataset = build_intraday_dataset(stock, nifty, nifty)
    train_intraday(dataset, model_name="intraday_xgb")
    stale = predict_intraday(dataset, model_name="intraday_xgb", now=stock[-1]["timestamp"] + timedelta(days=10))
    assert stale["status"] == "rejected"
    assert stale["reason"] == "stale_data"
    broken = dataset.copy()
    for column in INTRADAY_REQUIRED:
        broken.loc[broken.index[-1], column] = np.nan
    incomplete = predict_intraday(broken, model_name="intraday_xgb", now=stock[-1]["timestamp"])
    assert incomplete["status"] == "rejected"
    assert incomplete["reason"] == "incomplete_data"


def test_backtest_subtracts_costs_and_slippage() -> None:
    frame = pd.DataFrame({"target_return": [0.02, -0.01, 0.0]})
    result = run_backtest(frame, np.array([2, 0, 1]), cost=0.001, slippage=0.0005)
    assert result["trades"] == 2
    assert result["net_return"] < result["gross_return"]
    metrics = classification_metrics(
        np.array([2, 0, 1]),
        np.array([2, 0, 1]),
        np.array([[0.1, 0.1, 0.8], [0.8, 0.1, 0.1], [0.1, 0.8, 0.1]]),
    )
    assert metrics["accuracy"] == 1.0
    labelled = add_intraday_labels(
        pd.DataFrame({"open": [100.0, 100.0], "close": [101.0, 99.0]})
    )
    assert set(labelled["target"]) <= {"UP", "DOWN", "NEUTRAL"}
    swing = add_swing_labels(
        pd.DataFrame({"close": [100, 101, 102, 103, 104, 110], "adjusted_close": [100, 101, 102, 103, 104, 110]})
    )
    assert swing.iloc[0]["target"] == "UP"
    assert pd.isna(swing.iloc[-1]["target_id"])
