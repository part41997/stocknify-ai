"""In-memory research job registry with optional PostgreSQL persistence."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

UTC = timezone.utc
TERMINAL_STATUSES = {"COMPLETED", "PARTIAL", "FAILED"}


class ResearchJobStore:
    """Tracks PENDING/RUNNING/COMPLETED/PARTIAL/FAILED jobs for polling."""

    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}

    def create(self, *, query: str, exchange: str = "NSE", symbol: str | None = None) -> dict[str, Any]:
        now = datetime.now(tz=UTC).isoformat()
        job = {
            "id": str(uuid4()),
            "query": query,
            "symbol": symbol.upper() if symbol else None,
            "exchange": exchange.upper(),
            "status": "PENDING",
            "current_step": None,
            "steps": {},
            "coverage": None,
            "warnings": [],
            "error_message": None,
            "report": None,
            "persisted": False,
            "created_at": now,
            "started_at": None,
            "finished_at": None,
        }
        self._jobs[job["id"]] = job
        return deepcopy(job)

    def get(self, job_id: str) -> dict[str, Any] | None:
        job = self._jobs.get(job_id)
        return deepcopy(job) if job is not None else None

    def list_jobs(self) -> list[dict[str, Any]]:
        jobs = [deepcopy(job) for job in self._jobs.values()]
        jobs.sort(key=lambda item: item.get("finished_at") or item.get("created_at") or "", reverse=True)
        return jobs

    def update(self, job_id: str, **fields: Any) -> dict[str, Any]:
        job = self._jobs[job_id]
        job.update(fields)
        return deepcopy(job)

    def mark_running(self, job_id: str, step: str) -> dict[str, Any]:
        job = self._jobs[job_id]
        job["status"] = "RUNNING"
        job["current_step"] = step
        job["started_at"] = job["started_at"] or datetime.now(tz=UTC).isoformat()
        return deepcopy(job)

    def record_step(self, job_id: str, step: str, payload: dict[str, Any]) -> dict[str, Any]:
        job = self._jobs[job_id]
        job["current_step"] = step
        job["steps"][step] = payload
        return deepcopy(job)

    def finish(
        self,
        job_id: str,
        *,
        status: str,
        report: dict[str, Any] | None,
        warnings: list[str],
        coverage: dict[str, Any] | None,
        error_message: str | None = None,
        persisted: bool = False,
    ) -> dict[str, Any]:
        job = self._jobs[job_id]
        job["status"] = status
        job["current_step"] = None
        job["report"] = report
        job["warnings"] = warnings
        job["coverage"] = coverage
        job["error_message"] = error_message
        job["persisted"] = persisted
        job["finished_at"] = datetime.now(tz=UTC).isoformat()
        if report is not None:
            job["symbol"] = report.get("symbol") or job.get("symbol")
        return deepcopy(job)


job_store = ResearchJobStore()
