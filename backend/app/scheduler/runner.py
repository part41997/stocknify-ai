"""APScheduler lifecycle, job registration, and missed-job recovery."""

from __future__ import annotations

import os
import sys
from datetime import datetime, time
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import Settings
from app.core.logging import get_logger
from app.scheduler.calendar import IST, is_market_session, is_trading_day, now_ist
from app.scheduler.jobs import (
    closing_evaluation_job,
    daily_report_job,
    historical_company_refresh_job,
    intraday_prediction_refresh_job,
    morning_predictions_job,
    news_collection_job,
    price_updates_job,
    run_scheduled_job,
    social_sentiment_job,
    start_market_monitoring_job,
    technical_research_job,
)
from app.scheduler.store import monitor_store

logger = get_logger(__name__)

scheduler = AsyncIOScheduler()

JOB_SPECS: list[dict[str, Any]] = [
    {
        "id": "historical_company_refresh",
        "name": "Historical and company data refresh",
        "func": historical_company_refresh_job,
        "cron": {"hour": 8, "minute": 0, "day_of_week": "mon-fri"},
        "cron_expression": "0 8 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(8, 0),
    },
    {
        "id": "news_collection",
        "name": "News collection",
        "func": news_collection_job,
        "cron": {"hour": 8, "minute": 10, "day_of_week": "mon-fri"},
        "cron_expression": "10 8 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(8, 10),
    },
    {
        "id": "social_sentiment",
        "name": "Social sentiment",
        "func": social_sentiment_job,
        "cron": {"hour": 8, "minute": 20, "day_of_week": "mon-fri"},
        "cron_expression": "20 8 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(8, 20),
    },
    {
        "id": "technical_research",
        "name": "Technical research",
        "func": technical_research_job,
        "cron": {"hour": 8, "minute": 30, "day_of_week": "mon-fri"},
        "cron_expression": "30 8 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(8, 30),
    },
    {
        "id": "morning_predictions",
        "name": "Morning predictions",
        "func": morning_predictions_job,
        "cron": {"hour": 8, "minute": 40, "day_of_week": "mon-fri"},
        "cron_expression": "40 8 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(8, 40),
    },
    {
        "id": "start_market_monitoring",
        "name": "Start market monitoring",
        "func": start_market_monitoring_job,
        "cron": {"hour": 9, "minute": 15, "day_of_week": "mon-fri"},
        "cron_expression": "15 9 * * mon-fri",
        "misfire_grace_time": 1800,
        "recover_after": time(9, 15),
    },
    {
        "id": "price_updates",
        "name": "Price updates",
        "func": price_updates_job,
        "cron": {"minute": "*/5", "day_of_week": "mon-fri"},
        "cron_expression": "*/5 * * * mon-fri",
        "misfire_grace_time": 120,
        "recover_after": None,
        "interval_seconds": 300,
    },
    {
        "id": "intraday_prediction_refresh",
        "name": "Intraday prediction refresh",
        "func": intraday_prediction_refresh_job,
        "cron": {"minute": "*/15", "day_of_week": "mon-fri"},
        "cron_expression": "*/15 * * * mon-fri",
        "misfire_grace_time": 180,
        "recover_after": None,
        "interval_seconds": 900,
    },
    {
        "id": "closing_evaluation",
        "name": "Closing evaluation",
        "func": closing_evaluation_job,
        "cron": {"hour": 15, "minute": 35, "day_of_week": "mon-fri"},
        "cron_expression": "35 15 * * mon-fri",
        "misfire_grace_time": 1800,
        "recover_after": time(15, 35),
    },
    {
        "id": "daily_report",
        "name": "Daily report",
        "func": daily_report_job,
        "cron": {"hour": 16, "minute": 0, "day_of_week": "mon-fri"},
        "cron_expression": "0 16 * * mon-fri",
        "misfire_grace_time": 3600,
        "recover_after": time(16, 0),
    },
]


def start_scheduler(settings: Settings) -> None:
    if not settings.scheduler_enabled:
        logger.info("scheduler_disabled")
        return

    if scheduler.running:
        logger.info("scheduler_already_running")
        return

    scheduler.configure(timezone=settings.scheduler_timezone or "Asia/Kolkata")
    register_jobs()
    scheduler.start()
    logger.info("scheduler_started", timezone=settings.scheduler_timezone, jobs=[spec["id"] for spec in JOB_SPECS])


def register_jobs() -> list[str]:
    registered: list[str] = []
    expected = {spec["id"] for spec in JOB_SPECS}
    for job in list(scheduler.get_jobs()):
        if job.id not in expected:
            scheduler.remove_job(job.id)
    for spec in JOB_SPECS:
        scheduler.add_job(
            spec["func"],
            trigger=CronTrigger(timezone=IST, **spec["cron"]),
            id=spec["id"],
            name=spec["name"],
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=spec["misfire_grace_time"],
        )
        registered.append(spec["id"])
    ids = [job.id for job in scheduler.get_jobs()]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate scheduled job IDs are not allowed")
    return registered


def shutdown_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("scheduler_stopped")


def scheduler_snapshot() -> dict[str, Any]:
    jobs = []
    state = monitor_store.snapshot()
    stored = state.get("jobs") or {}
    running_jobs = {job.id: job for job in scheduler.get_jobs()} if scheduler.running else {}
    for spec in JOB_SPECS:
        job = running_jobs.get(spec["id"])
        last = stored.get(spec["id"]) or {}
        jobs.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "cron_expression": spec["cron_expression"],
                "interval_seconds": spec.get("interval_seconds"),
                "next_run_at": job.next_run_time.isoformat() if job and job.next_run_time else None,
                "last_run_at": last.get("finished_at") or last.get("started_at"),
                "last_status": last.get("status"),
                "last_reason": last.get("reason"),
                "max_instances": 1,
                "coalesce": True,
            }
        )
    return {
        "enabled": scheduler.running,
        "timezone": "Asia/Kolkata",
        "job_count": len(jobs),
        "jobs": jobs,
        "monitoring_active": state.get("monitoring_active"),
        "provider_health": state.get("provider_health") or {},
        "alerts": (state.get("alerts") or [])[:20],
        "logs": (state.get("logs") or [])[:50],
        "watch_snapshots": state.get("watch_snapshots") or {},
        "daily_reports": (state.get("daily_reports") or [])[:5],
        "data_label": "delayed",
        "live": False,
    }


async def recover_missed_jobs(now: datetime | None = None, *, force: bool = False) -> list[dict[str, Any]]:
    if not force and (os.environ.get("PYTEST_CURRENT_TEST") or "pytest" in sys.modules):
        return []
    current = now_ist(now)
    recovered: list[dict[str, Any]] = []
    if not is_trading_day(current):
        monitor_store.log("recovery_skipped", reason="non_trading_day", as_of=current.isoformat())
        return recovered

    for spec in JOB_SPECS:
        recover_after = spec.get("recover_after")
        if recover_after is None:
            continue
        if current.time() < recover_after:
            continue
        last = monitor_store.last_run(spec["id"])
        if _ran_successfully_today(last, current):
            continue
        monitor_store.log("job_recovery_started", job_key=spec["id"], as_of=current.isoformat())
        recovered.append(await run_scheduled_job(spec["id"], recovered=True, now=current))

    if is_market_session(current):
        if not _ran_successfully_today(monitor_store.last_run("start_market_monitoring"), current):
            recovered.append(await run_scheduled_job("start_market_monitoring", recovered=True, now=current))
        recovered.append(await run_scheduled_job("price_updates", recovered=True, now=current))
        recovered.append(await run_scheduled_job("intraday_prediction_refresh", recovered=True, now=current))
    monitor_store.log("recovery_finished", recovered=len(recovered), as_of=current.isoformat())
    return recovered


def _ran_successfully_today(last: dict[str, Any] | None, current: datetime) -> bool:
    if not last or last.get("status") not in {"ok", "skipped"}:
        return False
    stamp = last.get("finished_at") or last.get("started_at")
    if not stamp:
        return False
    try:
        ran_at = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    return now_ist(ran_at).date() == current.date()
