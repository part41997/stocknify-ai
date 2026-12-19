"""In-process WebSocket hub for dashboard updates."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import WebSocket

from app.core.logging import get_logger

logger = get_logger(__name__)


class DashboardHub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._clients.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            clients = list(self._clients)
        stale: list[WebSocket] = []
        for client in clients:
            try:
                await client.send_json(payload)
            except Exception as exc:  # noqa: BLE001
                logger.warning("dashboard_ws_send_failed", error=str(exc))
                stale.append(client)
        for client in stale:
            await self.disconnect(client)

    @property
    def client_count(self) -> int:
        return len(self._clients)


dashboard_hub = DashboardHub()
