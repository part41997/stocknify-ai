"""Optional PostgreSQL session for scheduled jobs."""

from __future__ import annotations

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal

logger = get_logger(__name__)


async def open_optional_session() -> AsyncSession | None:
    session = AsyncSessionLocal()
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)
        return session
    except Exception as exc:  # noqa: BLE001
        logger.info("scheduler_database_unavailable", error=str(exc))
        await session.close()
        return None


async def close_optional_session(session: AsyncSession | None) -> None:
    if session is not None:
        await session.close()
