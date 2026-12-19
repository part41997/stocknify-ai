"""Aggregate API router."""

from fastapi import APIRouter, Depends

from app.api.v1 import (
    analysis,
    auth,
    dashboard,
    financials,
    health,
    market,
    news,
    predictions,
    research,
    scheduler,
    sentiment,
    stocks,
    watchlist,
)
from app.core.auth import require_user
from app.core.config import get_settings

settings = get_settings()
protected = [Depends(require_user)]

api_router = APIRouter(prefix=settings.api_v1_prefix)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router, dependencies=protected)
api_router.include_router(watchlist.router, dependencies=protected)
api_router.include_router(stocks.router, dependencies=protected)
api_router.include_router(market.router, dependencies=protected)
api_router.include_router(financials.router, dependencies=protected)
api_router.include_router(news.router, dependencies=protected)
api_router.include_router(sentiment.router, dependencies=protected)
api_router.include_router(analysis.router, dependencies=protected)
api_router.include_router(predictions.router, dependencies=protected)
api_router.include_router(research.router, dependencies=protected)
api_router.include_router(scheduler.router, dependencies=protected)
api_router.include_router(scheduler.ws_router)
