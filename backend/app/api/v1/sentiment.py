"""Public social sentiment routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_sentiment_service
from app.schemas.common import CapabilityStatus
from app.services.sentiment_service import SentimentService

router = APIRouter(prefix="/sentiment", tags=["sentiment"])


@router.get("/capability", response_model=CapabilityStatus)
async def sentiment_capability(
    service: SentimentService = Depends(get_sentiment_service),
) -> CapabilityStatus:
    return service.capability()


@router.get("/{symbol}")
async def social_sentiment(
    symbol: str,
    company_name: str | None = Query(default=None),
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: SentimentService = Depends(get_sentiment_service),
) -> dict:
    return await service.get_sentiment(symbol, company_name=company_name, exchange=exchange)
