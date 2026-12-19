"""Scheduled job definitions for market monitoring."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from app.core.logging import get_logger
from app.scheduler.calendar import calendar_status, is_market_session, is_trading_day, now_ist
from app.scheduler.locks import acquire_job_lock, release_job_lock
from app.scheduler.monitoring import MonitoringService, run_with_session
from app.scheduler.persist import upsert_scheduled_job
from app.scheduler.session import close_optional_session, open_optional_session
from app.scheduler.store import monitor_store

logger = get_logger(__name__)

JobHandler = Callable[[MonitoringService], Awaitable[dict[str, Any]]]

JOB_HANDLERS: dict[str, JobHandler] = {
    "historical_company_refresh": lambda service: service.historical_company_refresh(),
    "news_collection": lambda service: service.news_collection(),
    "social_sentiment": lambda service: service.social_sentiment(),
    "technical_research": lambda service: service.technical_research(),
    "morning_predictions": lambda service: service.morning_predictions(),
    "start_market_monitoring": lambda service: service.start_market_monitoring(),
    "price_updates": lambda service: service.price_updates(),
    "intraday_prediction_refresh": lambda service: service.intraday_prediction_refresh(),
    "closing_evaluation": lambda service: service.closing_evaluation(),
    "daily_report": lambda service: service.daily_report(),
}

JOB_RULES: dict[str, dict[str, bool]] = {
    "historical_company_refresh": {"trading_day": True, "session": False, "predictions": False},
    "news_collection": {"trading_day": True, "session": False, "predictions": False},
    "social_sentiment": {"trading_day": True, "session": False, "predictions": False},
    "technical_research": {"trading_day": True, "session": False, "predictions": False},
    "morning_predictions": {"trading_day": True, "session": False, "predictions": True},
    "start_market_monitoring": {"trading_day": True, "session": False, "predictions": False},
    "price_updates": {"trading_day": True, "session": True, "predictions": False},
    "intraday_prediction_refresh": {"trading_day": True, "session": True, "predictions": True},
    "closing_evaluation": {"trading_day": True, "session": False, "predictions": True},
    "daily_report": {"trading_day": True, "session": False, "predictions": False},
}


async def run_scheduled_job(job_key: str, *, recovered: bool = False, now: datetime | None = None) -> dict[str, Any]:
    current = now_ist(now)
    rules = JOB_RULES[job_key]
    lock = await acquire_job_lock(job_key)
    if lock is None:
        payload = {
            "job_key": job_key,
            "status": "skipped",
            "reason": "already_running",
            "started_at": current.isoformat(),
            "finished_at": now_ist().isoformat(),
        }
        monitor_store.log("job_duplicate_skipped", job_key=job_key)
        return payload

    started = now_ist()
    try:
        skip_reason = _skip_reason(job_key, rules, current)
        if skip_reason:
            payload = {
                "job_key": job_key,
                "status": "skipped",
                "reason": skip_reason,
                "recovered": recovered,
                "started_at": started.isoformat(),
                "finished_at": now_ist().isoformat(),
                "market_status": calendar_status(current),
            }
            monitor_store.record_run(job_key, payload)
            monitor_store.log("job_skipped", **payload)
            await _persist_run(job_key, payload)
            return payload

        monitor_store.log("job_started", job_key=job_key, recovered=recovered)
        result = await run_with_session(JOB_HANDLERS[job_key])
        payload = {
            "job_key": job_key,
            "status": "ok" if result.get("status") != "skipped" else "skipped",
            "reason": result.get("reason"),
            "recovered": recovered,
            "started_at": started.isoformat(),
            "finished_at": now_ist().isoformat(),
            "result": _compact_result(result),
        }
        monitor_store.record_run(job_key, payload)
        monitor_store.log("job_finished", job_key=job_key, status=payload["status"])
        await _persist_run(job_key, payload)
        return payload
    except Exception as exc:  # noqa: BLE001
        payload = {
            "job_key": job_key,
            "status": "failed",
            "reason": str(exc),
            "recovered": recovered,
            "started_at": started.isoformat(),
            "finished_at": now_ist().isoformat(),
        }
        monitor_store.record_run(job_key, payload)
        monitor_store.log("job_failed", job_key=job_key, error=str(exc))
        await _persist_run(job_key, payload)
        logger.warning("scheduled_job_failed", job_key=job_key, error=str(exc))
        return payload
    finally:
        release_job_lock(lock)


def _skip_reason(job_key: str, rules: dict[str, bool], current: datetime) -> str | None:
    status = calendar_status(current)
    if rules["trading_day"] and not is_trading_day(current):
        if status.get("is_holiday"):
            return "exchange_holiday"
        return "non_trading_day"
    if rules["predictions"] and not is_trading_day(current):
        return "exchange_holiday" if status.get("is_holiday") else "non_trading_day"
    if rules["session"] and not is_market_session(current):
        return "outside_session"
    if job_key == "start_market_monitoring" and current.time().hour == 9 and current.time().minute < 15:
        return "before_open"
    return None


def _compact_result(result: dict[str, Any]) -> dict[str, Any]:
    compact = {
        "status": result.get("status"),
        "reason": result.get("reason"),
        "symbols": result.get("symbols"),
        "data_label": result.get("data_label", "delayed"),
        "live": False,
    }
    if "alerts" in result:
        compact["alert_count"] = len(result.get("alerts") or [])
    if "snapshots" in result:
        compact["snapshot_count"] = len(result.get("snapshots") or [])
    if "results" in result:
        compact["result_count"] = len(result.get("results") or [])
    return compact


async def _persist_run(job_key: str, payload: dict[str, Any]) -> None:
    session = await open_optional_session()
    try:
        await upsert_scheduled_job(
            session,
            job_key=job_key,
            name=job_key.replace("_", " "),
            description=None,
            cron_expression=None,
            interval_seconds=None,
            last_run_at=now_ist(),
            next_run_at=None,
            last_status=payload.get("status"),
            last_error=payload.get("reason") if payload.get("status") == "failed" else None,
            extra={"recovered": payload.get("recovered"), "result": payload.get("result")},
        )
    finally:
        await close_optional_session(session)


async def historical_company_refresh_job() -> None:
    await run_scheduled_job("historical_company_refresh")


async def news_collection_job() -> None:
    await run_scheduled_job("news_collection")


async def social_sentiment_job() -> None:
    await run_scheduled_job("social_sentiment")


async def technical_research_job() -> None:
    await run_scheduled_job("technical_research")


async def morning_predictions_job() -> None:
    await run_scheduled_job("morning_predictions")


async def start_market_monitoring_job() -> None:
    await run_scheduled_job("start_market_monitoring")


async def price_updates_job() -> None:
    await run_scheduled_job("price_updates")


async def intraday_prediction_refresh_job() -> None:
    await run_scheduled_job("intraday_prediction_refresh")


async def closing_evaluation_job() -> None:
    await run_scheduled_job("closing_evaluation")


async def daily_report_job() -> None:
    await run_scheduled_job("daily_report")
