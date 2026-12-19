"""Persist and load versioned model artifacts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib

from app.core.config import get_settings

UTC = timezone.utc


def artifacts_root() -> Path:
    path = Path(get_settings().ml_artifacts_dir)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def new_version() -> str:
    return datetime.now(tz=UTC).strftime("%Y%m%d%H%M%S")


def save_bundle(
    *,
    model_name: str,
    version: str,
    calibrated_model: Any,
    logistic_model: Any,
    metadata: dict[str, Any],
) -> Path:
    directory = artifacts_root() / model_name / version
    directory.mkdir(parents=True, exist_ok=True)
    joblib.dump(calibrated_model, directory / "model.joblib")
    joblib.dump(logistic_model, directory / "logistic.joblib")
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    latest = artifacts_root() / model_name / "latest.json"
    latest.write_text(json.dumps({"version": version, "path": str(directory)}, indent=2), encoding="utf-8")
    return directory


def load_latest(model_name: str) -> dict[str, Any] | None:
    latest = artifacts_root() / model_name / "latest.json"
    if not latest.exists():
        return None
    pointer = json.loads(latest.read_text(encoding="utf-8"))
    directory = Path(pointer["path"])
    metadata_path = directory / "metadata.json"
    model_path = directory / "model.joblib"
    if not metadata_path.exists() or not model_path.exists():
        return None
    return {
        "version": pointer["version"],
        "directory": str(directory),
        "model": joblib.load(model_path),
        "logistic": joblib.load(directory / "logistic.joblib") if (directory / "logistic.joblib").exists() else None,
        "metadata": json.loads(metadata_path.read_text(encoding="utf-8")),
    }
