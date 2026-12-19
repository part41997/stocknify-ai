"""Company news research routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_news_service
from app.schemas.common import CapabilityStatus
from app.services.news_service import NewsService

router = APIRouter(prefix="/news", tags=["news"])


@router.get("/capability", response_model=CapabilityStatus)
async def news_capability(service: NewsService = Depends(get_news_service)) -> CapabilityStatus:
    return service.capability()


@router.get("/{symbol}")
async def company_news(
    symbol: str,
    company_name: str | None = Query(default=None),
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: NewsService = Depends(get_news_service),
) -> dict:
    return await service.research(symbol, company_name=company_name, exchange=exchange)
