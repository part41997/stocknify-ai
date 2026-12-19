"""Quarterly financial analysis routes."""

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.api.deps import get_financial_service
from app.core.uploads import validate_financial_upload
from app.schemas.common import CapabilityStatus
from app.services.financial_service import FinancialService

router = APIRouter(prefix="/financials", tags=["financials"])


@router.get("/capability", response_model=CapabilityStatus)
async def financial_capability(
    service: FinancialService = Depends(get_financial_service),
) -> CapabilityStatus:
    return service.capability()


@router.get("/{symbol}")
async def quarterly_financials(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    quarters: int = Query(default=8, ge=4, le=8),
    service: FinancialService = Depends(get_financial_service),
) -> dict:
    return await service.get_quarterly_summary(symbol, exchange=exchange, quarters=quarters)


@router.post("/{symbol}/collect")
async def collect_financials(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: FinancialService = Depends(get_financial_service),
) -> dict:
    return await service.collect(symbol, exchange=exchange)


@router.post("/{symbol}/upload")
async def upload_financials(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    file: UploadFile = File(...),
    service: FinancialService = Depends(get_financial_service),
) -> dict:
    content = await file.read()
    filename = validate_financial_upload(file.filename, content, file.content_type)
    return await service.upload(symbol, filename, content, exchange=exchange)
