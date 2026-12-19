"""Local monitoring store used when PostgreSQL is unavailable."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from app.scheduler.calendar import now_ist

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
STATE_PATH = DATA_DIR / "monitor_state.json"
LOG_PATH = DATA_DIR / "monitoring.jsonl"
PREDICTION_PATH = DATA_DIR / "predictions.jsonl"
MAX_LOGS = 500
MAX_ALERTS = 200
MAX_RUNS = 300

_LOCK = Lock()


def _empty_state() -> dict[str, Any]:
    return {
        "jobs": {},
        "runs": [],
        "alerts": [],
        "logs": [],
        "provider_health": {},
        "watch_snapshots": {},
        "last_predictions": {},
        "daily_reports": [],
        "monitoring_active": False,
        "updated_at": None,
    }


class MonitorStore:
    def __init__(self) -> None:
        self.state = self._load()

    def snapshot(self) -> dict[str, Any]:
        with _LOCK:
            return json.loads(json.dumps(self.state))

    def log(self, event: str, **fields: Any) -> dict[str, Any]:
        entry = {
            "id": str(uuid4()),
            "at": now_ist().isoformat(),
            "event": event,
            **fields,
        }
        with _LOCK:
            self.state["logs"] = ([entry] + list(self.state.get("logs") or []))[:MAX_LOGS]
            self.state["updated_at"] = entry["at"]
            self._write_locked()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
        return entry

    def record_run(self, job_key: str, payload: dict[str, Any]) -> None:
        with _LOCK:
            jobs = dict(self.state.get("jobs") or {})
            jobs[job_key] = payload
            self.state["jobs"] = jobs
            self.state["runs"] = ([payload] + list(self.state.get("runs") or []))[:MAX_RUNS]
            self.state["updated_at"] = payload.get("finished_at") or payload.get("started_at")
            self._write_locked()

    def last_run(self, job_key: str) -> dict[str, Any] | None:
        with _LOCK:
            job = (self.state.get("jobs") or {}).get(job_key)
            return dict(job) if job else None

    def add_alert(self, alert: dict[str, Any]) -> dict[str, Any]:
        row = {"id": str(uuid4()), "at": now_ist().isoformat(), **alert}
        with _LOCK:
            self.state["alerts"] = ([row] + list(self.state.get("alerts") or []))[:MAX_ALERTS]
            self._write_locked()
        return row

    def store_prediction(self, payload: dict[str, Any]) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        row = {"id": str(uuid4()), "stored_at": datetime.now(tz=timezone.utc).isoformat(), **payload}
        with PREDICTION_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, default=str) + "\n")
        key = f"{payload.get('symbol')}:{payload.get('horizon')}"
        with _LOCK:
            last = dict(self.state.get("last_predictions") or {})
            last[key] = row
            self.state["last_predictions"] = last
            self._write_locked()

    def last_prediction(self, symbol: str, horizon: str) -> dict[str, Any] | None:
        with _LOCK:
            row = (self.state.get("last_predictions") or {}).get(f"{symbol}:{horizon}")
            return dict(row) if row else None

    def list_predictions(self, limit: int = 50) -> list[dict[str, Any]]:
        if not PREDICTION_PATH.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            lines = PREDICTION_PATH.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
            if len(rows) >= limit:
                break
        return rows

    def update_provider(self, name: str, payload: dict[str, Any]) -> None:
        with _LOCK:
            health = dict(self.state.get("provider_health") or {})
            current = dict(health.get(name) or {})
            current.update(payload)
            current["updated_at"] = now_ist().isoformat()
            health[name] = current
            self.state["provider_health"] = health
            self._write_locked()

    def set_watch_snapshot(self, symbol: str, payload: dict[str, Any]) -> None:
        with _LOCK:
            snapshots = dict(self.state.get("watch_snapshots") or {})
            snapshots[symbol] = payload
            self.state["watch_snapshots"] = snapshots
            self._write_locked()

    def set_monitoring_active(self, active: bool) -> None:
        with _LOCK:
            self.state["monitoring_active"] = active
            self._write_locked()

    def add_daily_report(self, report: dict[str, Any]) -> None:
        with _LOCK:
            self.state["daily_reports"] = ([report] + list(self.state.get("daily_reports") or []))[:30]
            self._write_locked()

    def _load(self) -> dict[str, Any]:
        if not STATE_PATH.exists():
            return _empty_state()
        try:
            payload = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return _empty_state()
        state = _empty_state()
        if isinstance(payload, dict):
            state.update(payload)
        return state

    def _write_locked(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(self.state, indent=2, default=str), encoding="utf-8")


monitor_store = MonitorStore()
