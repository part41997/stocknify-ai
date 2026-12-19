"""Async SQLAlchemy engine and session factory."""

from collections.abc import AsyncGenerator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()


def set_utc_timezone(dbapi_connection: object, _connection_record: object) -> None:
    """Force every PostgreSQL session to use UTC."""

    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    cursor.execute("SET TIME ZONE 'UTC'")
    cursor.close()


engine = create_async_engine(
    settings.database_url,
    echo=settings.app_debug,
    pool_pre_ping=True,
)
event.listen(engine.sync_engine, "connect", set_utc_timezone)


def create_sync_engine() -> Engine:
    """Synchronous engine for Alembic helpers, seed data, and scripts."""

    sync_engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
    event.listen(sync_engine, "connect", set_utc_timezone)
    return sync_engine


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a request-scoped async database session."""

    async with AsyncSessionLocal() as session:
        yield session
