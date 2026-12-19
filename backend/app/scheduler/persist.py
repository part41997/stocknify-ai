"""Persist scheduled-job state and provider logs when PostgreSQL is available."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.ops import DataSourceLog, ScheduledJob
from app.scheduler.calendar import now_ist

logger = get_logger(__name__)


async def upsert_scheduled_job(
    session: AsyncSession | None,
    *,
    job_key: str,
    name: str,
    description: str | None,
    cron_expression: str | None,
    interval_seconds: int | None,
    last_run_at: datetime | None,
    next_run_at: datetime | None,
    last_status: str | None,
    last_error: str | None,
    extra: dict[str, Any] | None = None,
) -> None:
    if session is None:
        return
    try:
        result = await session.execute(select(ScheduledJob).where(ScheduledJob.job_key == job_key))
        row = result.scalar_one_or_none()
        if row is None:
            row = ScheduledJob(job_key=job_key, name=name, timezone="Asia/Kolkata")
            session.add(row)
        row.name = name
        row.description = description
        row.cron_expression = cron_expression
        row.interval_seconds = interval_seconds
        row.timezone = "Asia/Kolkata"
        row.is_enabled = True
        row.last_run_at = last_run_at
        row.next_run_at = next_run_at
        row.last_status = last_status
        row.last_error = last_error
        row.extra = extra
        await session.commit()
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("scheduled_job_persist_failed", job_key=job_key, error=str(exc))
        await session.rollback()


async def log_data_source(
    session: AsyncSession | None,
    *,
    source_name: str,
    operation: str,
    status: str,
    records_fetched: int | None = None,
    records_written: int | None = None,
    error_message: str | None = None,
    request_meta: dict[str, Any] | None = None,
    started_at: datetime | None = None,
) -> None:
    if session is None:
        return
    try:
        session.add(
            DataSourceLog(
                source_name=source_name,
                operation=operation,
                status=status,
                records_fetched=records_fetched,
                records_written=records_written,
                started_at=started_at or now_ist(),
                finished_at=now_ist(),
                error_message=error_message,
                request_meta=request_meta,
            )
        )
        await session.commit()
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("data_source_log_persist_failed", source=source_name, error=str(exc))
        await session.rollback()
