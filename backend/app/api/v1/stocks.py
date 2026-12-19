"""Stock search routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_stock_service
from app.schemas.common import CapabilityStatus
from app.schemas.stock import StockSearchQuery, StockSummary
from app.services.stock_service import StockService

router = APIRouter(prefix="/stocks", tags=["stocks"])


@router.get("/capability", response_model=CapabilityStatus)
async def stock_capability(service: StockService = Depends(get_stock_service)) -> CapabilityStatus:
    return service.capability()


@router.get("/search", response_model=list[StockSummary])
async def search_stocks(
    q: str = Query(min_length=1, max_length=64),
    exchange: str | None = Query(default=None, pattern="^(NSE|BSE)$"),
    service: StockService = Depends(get_stock_service),
) -> list[StockSummary]:
    return await service.search(StockSearchQuery(q=q, exchange=exchange))
