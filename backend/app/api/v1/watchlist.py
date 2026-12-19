"""Watchlist routes."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_watchlist_service
from app.services.watchlist_service import WatchlistService

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


class WatchlistWrite(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = Field(default="NSE", pattern="^(NSE|BSE)$")
    name: str | None = None


@router.get("")
async def list_watchlist(service: WatchlistService = Depends(get_watchlist_service)) -> dict:
    return await service.list_items()


@router.post("")
async def add_watchlist_item(
    payload: WatchlistWrite,
    service: WatchlistService = Depends(get_watchlist_service),
) -> dict:
    return await service.add(payload.symbol, payload.exchange, payload.name)


@router.delete("/{symbol}")
async def remove_watchlist_item(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: WatchlistService = Depends(get_watchlist_service),
) -> dict:
    return await service.remove(symbol, exchange)
