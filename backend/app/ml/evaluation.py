"""Evaluation module for chronological holdout and walk-forward checks."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.ml.metrics import classification_metrics, compare_against_baseline
from app.ml.models import encode_labels, make_majority_baseline, make_xgboost, numeric_feature_frame, predict_proba_frame
from app.ml.splits import walk_forward_windows


def evaluate_split(model: Any, features: pd.DataFrame, labels: np.ndarray) -> dict[str, Any]:
    probabilities = predict_proba_frame(model, features)
    predictions = np.argmax(probabilities, axis=1)
    metrics = classification_metrics(labels, predictions, probabilities)
    return {"metrics": metrics, "predictions": predictions, "probabilities": probabilities}


def walk_forward_evaluate(frame: pd.DataFrame, feature_names: list[str], *, embargo: int = 0) -> dict[str, Any]:
    windows = walk_forward_windows(frame, min_train=80, test_size=20, step=20, embargo=embargo)
    fold_metrics: list[dict[str, float]] = []
    for train, test in windows:
        if train["target_id"].nunique() < 2 or test.empty:
            continue
        model = make_xgboost()
        model.fit(numeric_feature_frame(train, feature_names), encode_labels(train["target"]))
        evaluated = evaluate_split(model, numeric_feature_frame(test, feature_names), encode_labels(test["target"]))
        fold_metrics.append(evaluated["metrics"])
    if not fold_metrics:
        return {"folds": 0, "metrics": None}
    summary = {
        key: float(np.mean([fold[key] for fold in fold_metrics]))
        for key in ("accuracy", "precision", "recall", "f1", "brier")
    }
    return {"folds": len(fold_metrics), "metrics": summary}


def compare_models(model_eval: dict[str, Any], baseline_eval: dict[str, Any]) -> dict[str, Any]:
    return compare_against_baseline(model_eval["metrics"], baseline_eval["metrics"])


def majority_baseline_eval(train: pd.DataFrame, test: pd.DataFrame, feature_names: list[str]) -> dict[str, Any]:
    baseline = make_majority_baseline()
    baseline.fit(numeric_feature_frame(train, feature_names), encode_labels(train["target"]))
    return evaluate_split(baseline, numeric_feature_frame(test, feature_names), encode_labels(test["target"]))
