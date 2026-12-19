"""Inference module. Rejects incomplete or stale inputs and never invents probabilities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from app.ml.artifacts import load_latest
from app.ml.features import INTRADAY_FEATURES, INTRADAY_REQUIRED, SWING_FEATURES, SWING_REQUIRED, latest_complete_row
from app.ml.models import numeric_feature_frame, predict_proba_frame, probabilities_to_payload
from app.ml.training import DISCLAIMER

UTC = timezone.utc
IST = ZoneInfo("Asia/Kolkata")
DAILY_STALE_DAYS = 4


def predict_intraday(dataset: pd.DataFrame, *, model_name: str = "intraday_xgb", now: datetime | None = None) -> dict[str, Any]:
    return _predict(
        dataset,
        feature_names=INTRADAY_FEATURES,
        required=INTRADAY_REQUIRED,
        model_name=model_name,
        horizon="intraday",
        now=now,
    )


def predict_swing(dataset: pd.DataFrame, *, model_name: str = "swing_xgb", now: datetime | None = None) -> dict[str, Any]:
    return _predict(
        dataset,
        feature_names=SWING_FEATURES,
        required=SWING_REQUIRED,
        model_name=model_name,
        horizon="swing",
        now=now,
    )


def _predict(
    dataset: pd.DataFrame,
    *,
    feature_names: list[str],
    required: list[str],
    model_name: str,
    horizon: str,
    now: datetime | None,
) -> dict[str, Any]:
    current = now or datetime.now(tz=UTC)
    if dataset.empty:
        return _rejected(horizon, "incomplete_data", "No feature rows are available")
    latest = dataset.iloc[-1]
    timestamp = pd.Timestamp(latest["timestamp"]).to_pydatetime()
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    age_days = (current.astimezone(IST).date() - timestamp.astimezone(IST).date()).days
    if age_days > DAILY_STALE_DAYS:
        return _rejected(horizon, "stale_data", f"Latest candle is {age_days} days old")

    row, missing = latest_complete_row(dataset, required)
    if row is None:
        return _rejected(horizon, "incomplete_data", f"Missing required features: {', '.join(missing)}")

    bundle = load_latest(model_name)
    if bundle is None:
        return {
            "status": "research_only",
            "horizon": horizon,
            "reason": "model_not_trained",
            "disclaimer": DISCLAIMER,
            "feature_snapshot": _snapshot(row, feature_names),
        }

    features = numeric_feature_frame(pd.DataFrame([{name: row.get(name) for name in feature_names}]), feature_names)
    probabilities = predict_proba_frame(bundle["model"], features)[0]
    payload = probabilities_to_payload(probabilities)
    payload.update(
        {
            "status": "ok",
            "horizon": horizon,
            "model_name": model_name,
            "model_version": bundle["version"],
            "feature_snapshot": _snapshot(row, feature_names),
            "as_of": timestamp.isoformat(),
            "disclaimer": DISCLAIMER,
        }
    )
    return payload


def _rejected(horizon: str, reason: str, detail: str) -> dict[str, Any]:
    return {
        "status": "rejected",
        "horizon": horizon,
        "reason": reason,
        "detail": detail,
        "disclaimer": DISCLAIMER,
    }


def _snapshot(row: pd.Series, feature_names: list[str]) -> dict[str, Any]:
    snapshot = {}
    for name in feature_names:
        value = row.get(name)
        snapshot[name] = None if value is None or pd.isna(value) else float(value)
    snapshot["timestamp"] = pd.Timestamp(row["timestamp"]).isoformat()
    snapshot["trade_date"] = str(row.get("trade_date"))
    return snapshot
