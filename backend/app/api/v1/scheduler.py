"""Scheduler dashboard, monitoring logs, and dashboard websocket."""

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from app.core.auth import require_websocket_user
from app.core.exceptions import AppError
from app.scheduler.calendar import calendar_status
from app.scheduler.hub import dashboard_hub
from app.scheduler.jobs import JOB_HANDLERS, run_scheduled_job
from app.scheduler.runner import recover_missed_jobs, scheduler_snapshot
from app.scheduler.store import monitor_store

router = APIRouter(tags=["scheduler"])
ws_router = APIRouter(tags=["scheduler"])


@router.get("/scheduler")
async def scheduler_status() -> dict:
    payload = scheduler_snapshot()
    payload["market_status"] = calendar_status()
    payload["websocket_clients"] = dashboard_hub.client_count
    return payload


@router.get("/scheduler/logs")
async def scheduler_logs() -> dict:
    state = monitor_store.snapshot()
    return {"status": "ok", "items": state.get("logs") or []}


@router.get("/scheduler/alerts")
async def scheduler_alerts() -> dict:
    state = monitor_store.snapshot()
    return {"status": "ok", "items": state.get("alerts") or []}


@router.get("/scheduler/predictions")
async def scheduler_predictions() -> dict:
    return {"status": "ok", "items": monitor_store.list_predictions()}


@router.post("/scheduler/jobs/{job_key}/run")
async def run_job_now(job_key: str) -> dict:
    if job_key not in JOB_HANDLERS:
        raise HTTPException(status_code=404, detail="Unknown scheduled job")
    return await run_scheduled_job(job_key)


@router.post("/scheduler/recover")
async def recover_jobs() -> dict:
    recovered = await recover_missed_jobs()
    return {"status": "ok", "recovered": recovered}


@ws_router.websocket("/ws/dashboard")
async def dashboard_ws(websocket: WebSocket) -> None:
    try:
        await require_websocket_user(websocket)
    except AppError:
        await websocket.close(code=4401)
        return
    await dashboard_hub.connect(websocket)
    await websocket.send_json(
        {
            "type": "hello",
            "market_status": calendar_status(),
            "data_label": "delayed",
            "live": False,
            "snapshot": scheduler_snapshot(),
        }
    )
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await dashboard_hub.disconnect(websocket)
