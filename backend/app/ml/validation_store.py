"""Local store for prediction evaluation results."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
EVALUATION_PATH = DATA_DIR / "evaluations.jsonl"
_LOCK = Lock()


class ValidationStore:
    def list_results(self) -> list[dict[str, Any]]:
        if not EVALUATION_PATH.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            lines = EVALUATION_PATH.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        latest: dict[str, dict[str, Any]] = {}
        for line in lines:
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                key = str(payload.get("prediction_id") or payload.get("id"))
                latest[key] = payload
                rows.append(payload)
        return list(latest.values())

    def get(self, prediction_id: str) -> dict[str, Any] | None:
        for row in self.list_results():
            if str(row.get("prediction_id")) == str(prediction_id):
                return row
        return None

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {"id": payload.get("id") or str(uuid4()), **payload}
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with EVALUATION_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, default=str) + "\n")
        return row


validation_store = ValidationStore()
