"""Dashboard snapshot route."""

from fastapi import APIRouter, Depends

from app.api.deps import get_dashboard_service
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard_snapshot(service: DashboardService = Depends(get_dashboard_service)) -> dict:
    return await service.snapshot()
