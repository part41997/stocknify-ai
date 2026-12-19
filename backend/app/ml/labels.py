"""Three-class UP / DOWN / NEUTRAL labels with no future leakage in the features."""

from __future__ import annotations

import numpy as np
import pandas as pd

CLASS_TO_ID = {"DOWN": 0, "NEUTRAL": 1, "UP": 2}
ID_TO_CLASS = {value: key for key, value in CLASS_TO_ID.items()}
INTRADAY_THRESHOLD = 0.003
SWING_THRESHOLD = 0.01


def classify_return(value: float, threshold: float) -> str:
    if value > threshold:
        return "UP"
    if value < -threshold:
        return "DOWN"
    return "NEUTRAL"


def add_intraday_labels(frame: pd.DataFrame, threshold: float = INTRADAY_THRESHOLD) -> pd.DataFrame:
    labelled = frame.copy()
    session_return = (labelled["close"] - labelled["open"]) / labelled["open"].replace(0, np.nan)
    labelled["target_return"] = session_return
    labelled["target"] = session_return.apply(lambda value: classify_return(float(value), threshold) if pd.notna(value) else None)
    labelled["target_id"] = labelled["target"].map(CLASS_TO_ID)
    return labelled


def add_swing_labels(
    frame: pd.DataFrame,
    *,
    horizon: int = 5,
    threshold: float = SWING_THRESHOLD,
) -> pd.DataFrame:
    labelled = frame.copy()
    reference = labelled["adjusted_close"].fillna(labelled["close"])
    future = reference.shift(-horizon)
    swing_return = future / reference.replace(0, np.nan) - 1.0
    labelled["target_return"] = swing_return
    labelled["target"] = swing_return.apply(
        lambda value: classify_return(float(value), threshold) if pd.notna(value) else None
    )
    labelled["target_id"] = labelled["target"].map(CLASS_TO_ID)
    return labelled
