"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session_dep, get_health_service
from app.schemas.common import HealthResponse
from app.services.health_service import HealthService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(
    session: AsyncSession = Depends(db_session_dep),
    service: HealthService = Depends(get_health_service),
) -> HealthResponse:
    return await service.check(session)
