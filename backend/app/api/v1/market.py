"""Historical prices and intraday monitoring routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_market_service
from app.core.exceptions import AppError
from app.providers.exceptions import ProviderError
from app.schemas.common import CapabilityStatus
from app.schemas.stock import HistoricalBar
from app.services.market_service import MarketService

router = APIRouter(prefix="/market", tags=["market"])


@router.get("/capability", response_model=CapabilityStatus)
async def market_capability(service: MarketService = Depends(get_market_service)) -> CapabilityStatus:
    return service.capability()


@router.get("/overview")
async def market_overview(service: MarketService = Depends(get_market_service)) -> dict:
    return await service.get_overview()


@router.get("/quote/{symbol}")
async def market_quote(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: MarketService = Depends(get_market_service),
) -> dict:
    return await service.get_quote(symbol, exchange)


@router.get("/history/{symbol}", response_model=list[HistoricalBar])
async def historical_prices(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: MarketService = Depends(get_market_service),
) -> list[HistoricalBar]:
    return await service.get_history(symbol, exchange)


@router.post("/collect/history/{symbol}")
async def collect_history(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    interval: str = Query(default="1d", pattern="^(1d|1wk|1mo)$"),
    service: MarketService = Depends(get_market_service),
) -> dict:
    try:
        return await service.collect_history(symbol, exchange, interval=interval)
    except ProviderError as exc:
        raise AppError(str(exc), status_code=502, code="provider_error") from exc


@router.post("/collect/intraday/{symbol}")
async def collect_intraday(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    interval: str = Query(default="5m", pattern="^(5m|15m)$"),
    service: MarketService = Depends(get_market_service),
) -> dict:
    try:
        return await service.collect_intraday(symbol, exchange, interval=interval)
    except ProviderError as exc:
        raise AppError(str(exc), status_code=502, code="provider_error") from exc


@router.post("/collect/indices")
async def collect_indices(
    interval: str = Query(default="1d", pattern="^(1d|5m|15m)$"),
    service: MarketService = Depends(get_market_service),
) -> dict:
    try:
        return await service.collect_indices(interval=interval)
    except ProviderError as exc:
        raise AppError(str(exc), status_code=502, code="provider_error") from exc


@router.get("/intraday/{symbol}")
async def intraday_snapshot(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: MarketService = Depends(get_market_service),
) -> dict:
    return await service.get_intraday_snapshot(symbol, exchange)
