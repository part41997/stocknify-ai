"""Chronological train/validation/test splits and walk-forward windows."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class ChronologicalSplit:
    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame


def chronological_split(
    frame: pd.DataFrame,
    *,
    train_ratio: float = 0.70,
    validation_ratio: float = 0.15,
    embargo: int = 0,
) -> ChronologicalSplit:
    if frame.empty:
        empty = frame.copy()
        return ChronologicalSplit(empty, empty, empty)
    ordered = frame.sort_values("timestamp").reset_index(drop=True)
    n_rows = len(ordered)
    train_end = max(1, int(n_rows * train_ratio))
    validation_end = max(train_end + 1, int(n_rows * (train_ratio + validation_ratio)))
    validation_end = min(validation_end, n_rows - 1) if n_rows > 2 else n_rows
    train = ordered.iloc[:train_end].copy()
    validation = ordered.iloc[train_end:validation_end].copy()
    test = ordered.iloc[validation_end:].copy()
    if embargo > 0:
        train = train.iloc[:-embargo].copy() if len(train) > embargo else train.iloc[0:0].copy()
        validation = validation.iloc[:-embargo].copy() if len(validation) > embargo else validation.iloc[0:0].copy()
    return ChronologicalSplit(train=train, validation=validation, test=test)


def walk_forward_windows(
    frame: pd.DataFrame,
    *,
    min_train: int = 80,
    test_size: int = 20,
    step: int = 20,
    embargo: int = 0,
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    ordered = frame.sort_values("timestamp").reset_index(drop=True)
    windows: list[tuple[pd.DataFrame, pd.DataFrame]] = []
    start = min_train
    while start + test_size <= len(ordered):
        train_end = max(0, start - embargo)
        train = ordered.iloc[:train_end].copy()
        test = ordered.iloc[start : start + test_size].copy()
        if not train.empty:
            windows.append((train, test))
        start += step
    return windows
