"""Training module for the intraday and swing classifiers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

from app.ml.artifacts import new_version, save_bundle
from app.ml.backtest import run_backtest
from app.ml.evaluation import evaluate_split, walk_forward_evaluate
from app.ml.features import INTRADAY_FEATURES, INTRADAY_REQUIRED, SWING_FEATURES, SWING_REQUIRED
from app.ml.labels import add_intraday_labels, add_swing_labels
from app.ml.models import (
    XGB_PARAMS,
    calibrate_prefit,
    encode_labels,
    feature_importance,
    make_logistic,
    make_majority_baseline,
    make_xgboost,
    numeric_feature_frame,
)
from app.ml.splits import chronological_split

UTC = timezone.utc
MIN_TRAINING_ROWS = 80


def train_intraday(dataset: pd.DataFrame, *, model_name: str = "intraday_xgb") -> dict[str, Any]:
    labelled = add_intraday_labels(dataset)
    return _train(labelled, INTRADAY_FEATURES, INTRADAY_REQUIRED, horizon="intraday", model_name=model_name)


def train_swing(dataset: pd.DataFrame, *, model_name: str = "swing_xgb") -> dict[str, Any]:
    labelled = add_swing_labels(dataset)
    return _train(labelled, SWING_FEATURES, SWING_REQUIRED, horizon="swing", model_name=model_name)


def _train(
    labelled: pd.DataFrame,
    feature_names: list[str],
    required: list[str],
    *,
    horizon: str,
    model_name: str,
) -> dict[str, Any]:
    usable = labelled.dropna(subset=[*required, "target_id"]).copy()
    if len(usable) < MIN_TRAINING_ROWS or usable["target_id"].nunique() < 2:
        return {
            "status": "research_only",
            "horizon": horizon,
            "reason": "insufficient_training_data",
            "rows": int(len(usable)),
            "required_rows": MIN_TRAINING_ROWS,
        }

    embargo = 5 if horizon == "swing" else 0
    split = chronological_split(usable, embargo=embargo)
    if split.validation.empty or split.test.empty:
        return {
            "status": "research_only",
            "horizon": horizon,
            "reason": "insufficient_training_data",
            "rows": int(len(usable)),
            "required_rows": MIN_TRAINING_ROWS,
        }

    x_train, y_train = numeric_feature_frame(split.train, feature_names), encode_labels(split.train["target"])
    x_val, y_val = numeric_feature_frame(split.validation, feature_names), encode_labels(split.validation["target"])
    x_test, y_test = numeric_feature_frame(split.test, feature_names), encode_labels(split.test["target"])

    xgb = make_xgboost()
    xgb.fit(x_train, y_train)
    logistic = make_logistic()
    logistic.fit(x_train, y_train)
    majority = make_majority_baseline()
    majority.fit(x_train, y_train)

    calibrated = xgb
    calibration_status = "uncalibrated"
    if len(set(y_val.tolist())) >= 2:
        try:
            calibrated = calibrate_prefit(xgb, x_val, y_val)
            calibration_status = "sigmoid"
        except ValueError:
            calibrated = xgb
            calibration_status = "uncalibrated"

    test_eval = evaluate_split(calibrated, x_test, y_test)
    logistic_eval = evaluate_split(logistic, x_test, y_test)
    majority_eval = evaluate_split(majority, x_test, y_test)
    walk_forward = walk_forward_evaluate(usable, feature_names, embargo=embargo)
    backtest = run_backtest(split.test, test_eval["predictions"])
    importance = feature_importance(calibrated, feature_names)
    version = new_version()
    metadata = {
        "model_name": model_name,
        "version": version,
        "horizon": horizon,
        "algorithm": "xgboost",
        "trained_at": datetime.now(tz=UTC).isoformat(),
        "feature_schema": feature_names,
        "required_features": required,
        "hyperparameters": XGB_PARAMS,
        "calibration": calibration_status,
        "rows": {
            "usable": int(len(usable)),
            "train": int(len(split.train)),
            "validation": int(len(split.validation)),
            "test": int(len(split.test)),
        },
        "metrics": {
            "xgboost": test_eval["metrics"],
            "logistic_regression": logistic_eval["metrics"],
            "majority_baseline": majority_eval["metrics"],
        },
        "walk_forward": walk_forward,
        "backtest": backtest,
        "feature_importance": importance,
        "disclaimer": DISCLAIMER,
    }
    directory = save_bundle(
        model_name=model_name,
        version=version,
        calibrated_model=calibrated,
        logistic_model=logistic,
        metadata=metadata,
    )
    metadata["artifact_path"] = str(directory)
    metadata["status"] = "trained"
    return metadata


DISCLAIMER = (
    "These probabilities are model estimates from historical data. "
    "They are not guaranteed and are not investment advice."
)
