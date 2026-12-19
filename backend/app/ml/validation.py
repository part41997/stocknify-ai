"""Horizon-aware prediction validation. Outcomes are scored only after the target finishes."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any

import numpy as np

from app.ml.backtest import DEFAULT_COST, DEFAULT_SLIPPAGE
from app.ml.labels import CLASS_TO_ID, INTRADAY_THRESHOLD, SWING_THRESHOLD, classify_return
from app.ml.metrics import multiclass_brier
from app.scheduler.calendar import add_trading_sessions, is_trading_day, next_trading_day, now_ist, session_bounds

BUCKETS = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
DETERIORATION_ACCURACY_DROP = 0.08
DETERIORATION_BRIER_RISE = 0.05
MIN_DETERIORATION_SAMPLES = 10


def horizon_target(prediction: dict[str, Any]) -> tuple[datetime, date] | None:
    horizon = prediction.get("horizon")
    stamp = prediction.get("as_of") or prediction.get("predicted_at") or prediction.get("stored_at")
    if not stamp or horizon not in {"intraday", "swing"}:
        return None
    reference = _parse_time(stamp)
    day = reference.date()
    if horizon == "intraday":
        session_day = day if is_trading_day(day) else next_trading_day(day)
        predicted_at = _parse_time(prediction.get("predicted_at") or prediction.get("stored_at") or stamp)
        close_time = session_bounds(session_day)[1].time()
        if predicted_at.date() > session_day or (predicted_at.date() == session_day and predicted_at.time() > close_time):
            session_day = next_trading_day(session_day)
        return session_bounds(session_day)[1], session_day
    target_day = add_trading_sessions(day if is_trading_day(day) else next_trading_day(day), 5)
    return session_bounds(target_day)[1], target_day


def horizon_finished(prediction: dict[str, Any], now: datetime | None = None) -> bool:
    target = horizon_target(prediction)
    if target is None:
        return False
    return now_ist(now) >= target[0]


def evaluate_prediction(
    prediction: dict[str, Any],
    candles: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    nifty_candles: list[dict[str, Any]] | None = None,
    sector: str | None = None,
    cost: float = DEFAULT_COST,
    slippage: float = DEFAULT_SLIPPAGE,
) -> dict[str, Any]:
    current = now_ist(now)
    base = {
        "prediction_id": prediction.get("id"),
        "symbol": prediction.get("symbol"),
        "exchange": prediction.get("exchange") or "NSE",
        "horizon": prediction.get("horizon"),
        "model_version": prediction.get("model_version"),
        "predicted_at": prediction.get("predicted_at") or prediction.get("stored_at"),
        "predicted_direction": prediction.get("direction"),
        "up_probability": prediction.get("up_probability"),
        "down_probability": prediction.get("down_probability"),
        "neutral_probability": prediction.get("neutral_probability"),
        "sector": sector or prediction.get("sector") or "unknown",
        "evaluated_at": current.isoformat(),
        "retrained": False,
    }
    if prediction.get("status") not in {None, "ok"} or not prediction.get("direction"):
        return {**base, "status": "insufficient_data", "reason": "prediction_incomplete"}
    if not horizon_finished(prediction, current):
        target = horizon_target(prediction)
        return {
            **base,
            "status": "pending",
            "reason": "horizon_incomplete",
            "target_at": target[0].isoformat() if target else None,
        }

    target = horizon_target(prediction)
    assert target is not None
    realized = _realized_return(prediction.get("horizon"), candles, target[1], prediction)
    if realized is None:
        return {**base, "status": "insufficient_data", "reason": "missing_prices", "target_at": target[0].isoformat()}

    threshold = INTRADAY_THRESHOLD if prediction.get("horizon") == "intraday" else SWING_THRESHOLD
    actual_direction = classify_return(realized["actual_return"], threshold)
    predicted = str(prediction["direction"])
    position = 1.0 if predicted == "UP" else -1.0 if predicted == "DOWN" else 0.0
    round_trip = 2 * (cost + slippage)
    strategy = position * realized["actual_return"] - (round_trip if position else 0.0)
    buy_hold = realized["actual_return"] - round_trip
    momentum_position = _momentum_position(realized.get("prior_return"), threshold)
    momentum = momentum_position * realized["actual_return"] - (round_trip if momentum_position else 0.0)
    probabilities = _probability_vector(prediction)
    return {
        **base,
        "status": "evaluated",
        "target_at": target[0].isoformat(),
        "target_date": target[1].isoformat(),
        "actual_return": realized["actual_return"],
        "actual_direction": actual_direction,
        "was_correct": predicted == actual_direction,
        "strategy_return": strategy,
        "buy_hold_return": buy_hold,
        "momentum_return": momentum,
        "market_condition": _market_condition(nifty_candles or [], target[1], prediction.get("horizon")),
        "probabilities": probabilities,
        "transaction_cost": cost,
        "slippage": slippage,
    }


def summarize_evaluations(rows: list[dict[str, Any]], *, total_predictions: int | None = None) -> dict[str, Any]:
    evaluated = [row for row in rows if row.get("status") == "evaluated"]
    insufficient = [row for row in rows if row.get("status") == "insufficient_data"]
    pending = [row for row in rows if row.get("status") == "pending"]
    coverage_base = total_predictions if total_predictions is not None else len(rows)
    summary = {
        "evaluated": len(evaluated),
        "insufficient_data": len(insufficient),
        "pending": len(pending),
        "coverage": (len(evaluated) / coverage_base) if coverage_base else 0.0,
        "overall_accuracy": None,
        "class_accuracy": {"UP": None, "DOWN": None, "NEUTRAL": None},
        "precision": {"UP": None, "DOWN": None, "NEUTRAL": None, "macro": None},
        "recall": {"UP": None, "DOWN": None, "NEUTRAL": None, "macro": None},
        "brier": None,
        "calibration": [],
        "strategy": {"net_return": 0.0, "buy_hold_return": 0.0, "momentum_return": 0.0, "trades": 0},
        "by_stock": {},
        "by_sector": {},
        "by_market_condition": {},
        "by_model_version": {},
    }
    if not evaluated:
        return summary

    y_true = np.array([CLASS_TO_ID[row["actual_direction"]] for row in evaluated])
    y_pred = np.array([CLASS_TO_ID[row["predicted_direction"]] for row in evaluated])
    probabilities = np.array([row.get("probabilities") or [1 / 3, 1 / 3, 1 / 3] for row in evaluated], dtype=float)
    summary["overall_accuracy"] = float(np.mean(y_true == y_pred))
    summary["brier"] = multiclass_brier(y_true, probabilities)
    for label, class_id in CLASS_TO_ID.items():
        predicted_mask = y_pred == class_id
        actual_mask = y_true == class_id
        summary["class_accuracy"][label] = float(np.mean(y_true[predicted_mask] == class_id)) if predicted_mask.any() else None
        true_positive = float(np.sum((y_pred == class_id) & (y_true == class_id)))
        summary["precision"][label] = true_positive / float(predicted_mask.sum()) if predicted_mask.any() else None
        summary["recall"][label] = true_positive / float(actual_mask.sum()) if actual_mask.any() else None
    precision_values = [value for value in summary["precision"].values() if isinstance(value, float)]
    recall_values = [value for key, value in summary["recall"].items() if key != "macro" and isinstance(value, float)]
    summary["precision"]["macro"] = float(np.mean(precision_values)) if precision_values else None
    summary["recall"]["macro"] = float(np.mean(recall_values)) if recall_values else None
    summary["calibration"] = _calibration(evaluated)
    summary["strategy"] = {
        "net_return": float(sum(row.get("strategy_return") or 0.0 for row in evaluated)),
        "buy_hold_return": float(sum(row.get("buy_hold_return") or 0.0 for row in evaluated)),
        "momentum_return": float(sum(row.get("momentum_return") or 0.0 for row in evaluated)),
        "trades": sum(1 for row in evaluated if row.get("predicted_direction") in {"UP", "DOWN"}),
        "transaction_cost": DEFAULT_COST,
        "slippage": DEFAULT_SLIPPAGE,
    }
    summary["by_stock"] = _group_accuracy(evaluated, "symbol")
    summary["by_sector"] = _group_accuracy(evaluated, "sector")
    summary["by_market_condition"] = _group_accuracy(evaluated, "market_condition")
    summary["by_model_version"] = _group_accuracy(evaluated, "model_version")
    summary["equity_curve"] = _equity_curve(evaluated)
    return summary


def period_reports(rows: list[dict[str, Any]], period: str) -> list[dict[str, Any]]:
    evaluated = [row for row in rows if row.get("status") == "evaluated"]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in evaluated:
        stamp = _parse_time(row.get("evaluated_at") or row.get("target_at"))
        key = stamp.strftime("%G-W%V") if period == "weekly" else stamp.strftime("%Y-%m")
        grouped[key].append(row)
    reports = []
    for key in sorted(grouped):
        summary = summarize_evaluations(grouped[key], total_predictions=len(grouped[key]))
        reports.append({"period": key, "period_type": period, **summary})
    return reports


def detect_deterioration(rows: list[dict[str, Any]]) -> dict[str, Any]:
    evaluated = [row for row in rows if row.get("status") == "evaluated"]
    evaluated.sort(key=lambda row: row.get("evaluated_at") or "")
    if len(evaluated) < MIN_DETERIORATION_SAMPLES * 2:
        return {"status": "insufficient_history", "deteriorated": False, "samples": len(evaluated)}
    recent = evaluated[-MIN_DETERIORATION_SAMPLES:]
    previous = evaluated[-MIN_DETERIORATION_SAMPLES * 2 : -MIN_DETERIORATION_SAMPLES]
    recent_summary = summarize_evaluations(recent, total_predictions=len(recent))
    previous_summary = summarize_evaluations(previous, total_predictions=len(previous))
    accuracy_drop = (previous_summary["overall_accuracy"] or 0) - (recent_summary["overall_accuracy"] or 0)
    brier_rise = (recent_summary["brier"] or 0) - (previous_summary["brier"] or 0)
    deteriorated = accuracy_drop >= DETERIORATION_ACCURACY_DROP or brier_rise >= DETERIORATION_BRIER_RISE
    return {
        "status": "ok",
        "deteriorated": deteriorated,
        "accuracy_drop": accuracy_drop,
        "brier_rise": brier_rise,
        "recent_accuracy": recent_summary["overall_accuracy"],
        "previous_accuracy": previous_summary["overall_accuracy"],
        "recent_brier": recent_summary["brier"],
        "previous_brier": previous_summary["brier"],
        "samples": MIN_DETERIORATION_SAMPLES,
        "retrain_recommended": False,
    }


def _realized_return(
    horizon: str | None,
    candles: list[dict[str, Any]],
    target_day: date,
    prediction: dict[str, Any],
) -> dict[str, float] | None:
    ordered = sorted(candles, key=lambda row: str(row.get("timestamp") or row.get("trade_date") or ""))
    by_day = {_candle_day(row): row for row in ordered}
    target = by_day.get(target_day)
    if target is None:
        return None
    if horizon == "intraday":
        open_price = _price(target, "open")
        close_price = _price(target, "close")
        if open_price in {None, 0} or close_price is None:
            return None
        prior = _prior_return(ordered, target_day)
        return {"actual_return": (close_price - open_price) / open_price, "prior_return": prior}
    reference_day = _parse_time(prediction.get("as_of") or prediction.get("predicted_at") or prediction.get("stored_at")).date()
    reference = by_day.get(reference_day) or _last_on_or_before(ordered, reference_day)
    if reference is None:
        return None
    start = _price(reference, "adjusted_close") or _price(reference, "close")
    end = _price(target, "adjusted_close") or _price(target, "close")
    if start in {None, 0} or end is None:
        return None
    prior = _prior_swing_return(ordered, reference_day)
    return {"actual_return": end / start - 1.0, "prior_return": prior}


def _momentum_position(prior_return: float | None, threshold: float) -> float:
    if prior_return is None:
        return 0.0
    direction = classify_return(prior_return, threshold)
    if direction == "UP":
        return 1.0
    if direction == "DOWN":
        return -1.0
    return 0.0


def _market_condition(candles: list[dict[str, Any]], target_day: date, horizon: str | None) -> str:
    ordered = sorted(candles, key=lambda row: str(row.get("timestamp") or ""))
    window = [row for row in ordered if _candle_day(row) <= target_day]
    lookback = 5 if horizon == "swing" else 20
    if len(window) <= lookback:
        return "unknown"
    start = _price(window[-lookback - 1], "close")
    end = _price(window[-1], "close")
    if start in {None, 0} or end is None:
        return "unknown"
    change = end / start - 1.0
    if change > 0.02:
        return "uptrend"
    if change < -0.02:
        return "downtrend"
    return "range"


def _calibration(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets = []
    for low, high in BUCKETS:
        selected = []
        for row in rows:
            confidence = max(
                float(row.get("up_probability") or 0),
                float(row.get("down_probability") or 0),
                float(row.get("neutral_probability") or 0),
            )
            if low <= confidence < high:
                selected.append(row)
        buckets.append(
            {
                "bucket": f"{low:.1f}-{min(high, 1.0):.1f}",
                "count": len(selected),
                "mean_confidence": float(np.mean([
                    max(float(row.get("up_probability") or 0), float(row.get("down_probability") or 0), float(row.get("neutral_probability") or 0))
                    for row in selected
                ])) if selected else None,
                "accuracy": float(np.mean([1.0 if row.get("was_correct") else 0.0 for row in selected])) if selected else None,
            }
        )
    return buckets


def _group_accuracy(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get(key) or "unknown")].append(row)
    result = {}
    for name, items in grouped.items():
        result[name] = {
            "count": len(items),
            "accuracy": float(np.mean([1.0 if item.get("was_correct") else 0.0 for item in items])),
            "net_return": float(sum(item.get("strategy_return") or 0.0 for item in items)),
        }
    return result


def _equity_curve(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(rows, key=lambda row: row.get("evaluated_at") or "")
    strategy = buy_hold = momentum = 0.0
    curve = []
    for row in ordered:
        strategy += float(row.get("strategy_return") or 0.0)
        buy_hold += float(row.get("buy_hold_return") or 0.0)
        momentum += float(row.get("momentum_return") or 0.0)
        curve.append(
            {
                "evaluated_at": row.get("evaluated_at"),
                "strategy": strategy,
                "buy_hold": buy_hold,
                "momentum": momentum,
            }
        )
    return curve


def _probability_vector(prediction: dict[str, Any]) -> list[float]:
    values = [
        float(prediction.get("down_probability") or 0.0),
        float(prediction.get("neutral_probability") or 0.0),
        float(prediction.get("up_probability") or 0.0),
    ]
    total = sum(values)
    if total <= 0:
        return [1 / 3, 1 / 3, 1 / 3]
    return [value / total for value in values]


def _prior_return(candles: list[dict[str, Any]], day: date) -> float | None:
    previous = [row for row in candles if _candle_day(row) < day]
    if not previous:
        return None
    row = previous[-1]
    open_price = _price(row, "open")
    close_price = _price(row, "close")
    if open_price in {None, 0} or close_price is None:
        return None
    return (close_price - open_price) / open_price


def _prior_swing_return(candles: list[dict[str, Any]], day: date) -> float | None:
    previous = [row for row in candles if _candle_day(row) <= day]
    if len(previous) < 6:
        return None
    start = _price(previous[-6], "close")
    end = _price(previous[-1], "close")
    if start in {None, 0} or end is None:
        return None
    return end / start - 1.0


def _last_on_or_before(candles: list[dict[str, Any]], day: date) -> dict[str, Any] | None:
    eligible = [row for row in candles if _candle_day(row) <= day]
    return eligible[-1] if eligible else None


def _candle_day(row: dict[str, Any]) -> date:
    if row.get("trade_date"):
        return date.fromisoformat(str(row["trade_date"])[:10])
    return _parse_time(row.get("timestamp")).date()


def _price(row: dict[str, Any], field: str) -> float | None:
    value = row.get(field)
    if value is None:
        return None
    return float(value)


def _parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return now_ist(value)
    return now_ist(datetime.fromisoformat(str(value).replace("Z", "+00:00")))
