"""Classification metrics used by training and evaluation."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

from app.ml.labels import CLASS_TO_ID


def multiclass_brier(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    classes = [CLASS_TO_ID["DOWN"], CLASS_TO_ID["NEUTRAL"], CLASS_TO_ID["UP"]]
    one_hot = np.zeros_like(probabilities, dtype=float)
    for index, label in enumerate(y_true):
        if int(label) in classes:
            one_hot[index, int(label)] = 1.0
    return float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))


def classification_metrics(y_true: np.ndarray, y_pred: np.ndarray, probabilities: np.ndarray) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, average="macro", zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "brier": multiclass_brier(y_true, probabilities),
    }


def compare_against_baseline(model_metrics: dict[str, float], baseline_metrics: dict[str, float]) -> dict[str, Any]:
    return {
        "model": model_metrics,
        "baseline": baseline_metrics,
        "accuracy_delta": model_metrics["accuracy"] - baseline_metrics["accuracy"],
        "f1_delta": model_metrics["f1"] - baseline_metrics["f1"],
        "brier_delta": baseline_metrics["brier"] - model_metrics["brier"],
    }
