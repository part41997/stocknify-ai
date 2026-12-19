"""Technical analysis routes."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_technical_service
from app.schemas.common import CapabilityStatus
from app.services.technical_service import TechnicalService

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/capability", response_model=CapabilityStatus)
async def analysis_capability(
    service: TechnicalService = Depends(get_technical_service),
) -> CapabilityStatus:
    return service.capability()


@router.get("/technical/{symbol}")
async def technical_analysis(
    symbol: str,
    interval: str = Query(default="1d", pattern="^(1d|15m|5m)$"),
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    as_of: datetime | None = Query(default=None),
    service: TechnicalService = Depends(get_technical_service),
) -> dict:
    return await service.get_indicators(symbol, interval=interval, exchange=exchange, as_of=as_of)
