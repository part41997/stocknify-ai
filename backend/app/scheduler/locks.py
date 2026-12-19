"""Prevent overlapping runs of the same scheduled job."""

from __future__ import annotations

import asyncio

_LOCKS: dict[str, asyncio.Lock] = {}
_GUARD = asyncio.Lock()


async def acquire_job_lock(job_key: str) -> asyncio.Lock | None:
    async with _GUARD:
        lock = _LOCKS.setdefault(job_key, asyncio.Lock())
    if lock.locked():
        return None
    await lock.acquire()
    return lock


def release_job_lock(lock: asyncio.Lock | None) -> None:
    if lock is not None and lock.locked():
        lock.release()
