"""XGBoost classifiers, logistic baselines, and probability calibration."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from app.ml.labels import CLASS_TO_ID, ID_TO_CLASS

XGB_PARAMS = {
    "n_estimators": 120,
    "max_depth": 4,
    "learning_rate": 0.08,
    "subsample": 0.9,
    "colsample_bytree": 0.9,
    "objective": "multi:softprob",
    "num_class": 3,
    "eval_metric": "mlogloss",
    "n_jobs": 2,
    "random_state": 42,
}


def make_xgboost() -> XGBClassifier:
    return XGBClassifier(**XGB_PARAMS)


def make_logistic() -> Pipeline:
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(max_iter=400)),
        ]
    )


def make_majority_baseline() -> Pipeline:
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("model", DummyClassifier(strategy="most_frequent")),
        ]
    )


class ProbabilityCalibrator:
    """Sigmoid calibration of a fitted classifier using a chronological validation set."""

    def __init__(self, base_model: Any) -> None:
        self.base_model = base_model
        self.calibrator = LogisticRegression(max_iter=400)
        self.classes_ = np.array([0, 1, 2])

    def fit(self, features: pd.DataFrame, labels: np.ndarray) -> "ProbabilityCalibrator":
        raw = predict_proba_frame(self.base_model, features)
        self.calibrator.fit(raw, labels)
        self.classes_ = np.asarray(self.calibrator.classes_)
        return self

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        raw = predict_proba_frame(self.base_model, features)
        calibrated = np.asarray(self.calibrator.predict_proba(raw), dtype=float)
        aligned = np.zeros((len(features), 3), dtype=float)
        for index, class_id in enumerate(self.classes_):
            aligned[:, int(class_id)] = calibrated[:, index]
        row_sums = aligned.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1.0
        return aligned / row_sums

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        return np.argmax(self.predict_proba(features), axis=1)


def calibrate_prefit(model: Any, x_val: pd.DataFrame, y_val: np.ndarray) -> Any:
    calibrated = ProbabilityCalibrator(model)
    calibrated.fit(x_val, y_val)
    return calibrated


def predict_proba_frame(model: Any, features: pd.DataFrame) -> np.ndarray:
    probabilities = np.asarray(model.predict_proba(features), dtype=float)
    if probabilities.shape[1] == 3:
        return probabilities
    aligned = np.zeros((len(features), 3), dtype=float)
    classes = list(getattr(model, "classes_", range(probabilities.shape[1])))
    for index, class_id in enumerate(classes):
        aligned[:, int(class_id)] = probabilities[:, index]
    return aligned


def probabilities_to_payload(probabilities: np.ndarray) -> dict[str, Any]:
    down, neutral, up = [float(value) for value in probabilities]
    direction = ID_TO_CLASS[int(np.argmax(probabilities))]
    return {
        "direction": direction,
        "up_probability": round(up, 6),
        "down_probability": round(down, 6),
        "neutral_probability": round(neutral, 6),
    }


def feature_importance(model: Any, feature_names: list[str]) -> dict[str, float]:
    booster = getattr(model, "base_model", model)
    if hasattr(booster, "feature_importances_"):
        values = booster.feature_importances_
        return {name: float(values[index]) for index, name in enumerate(feature_names)}
    return {}


def encode_labels(series: pd.Series) -> np.ndarray:
    return series.map(CLASS_TO_ID).to_numpy(dtype=int)


def numeric_feature_frame(frame: pd.DataFrame, feature_names: list[str]) -> pd.DataFrame:
    numeric = frame.loc[:, feature_names].apply(pd.to_numeric, errors="coerce")
    return numeric.astype(float)
