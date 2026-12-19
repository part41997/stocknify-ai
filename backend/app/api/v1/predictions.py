"""Prediction and performance tracking routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import db_session_dep, get_prediction_service
from app.schemas.common import CapabilityStatus
from app.services.prediction_service import PredictionService
from app.services.validation_service import ValidationService
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/predictions", tags=["predictions"])


@router.get("/capability", response_model=CapabilityStatus)
async def prediction_capability(
    service: PredictionService = Depends(get_prediction_service),
) -> CapabilityStatus:
    return service.capability()


@router.get("/performance")
async def prediction_performance(
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    return await service.performance_summary()


@router.get("/validation")
async def prediction_validation(session: AsyncSession = Depends(db_session_dep)) -> dict:
    return ValidationService(session=session).report()


@router.post("/validation/run")
async def run_prediction_validation(session: AsyncSession = Depends(db_session_dep)) -> dict:
    return await ValidationService(session=session).run()


@router.get("/history")
async def prediction_history(
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    from app.services.dashboard_service import DashboardService

    return await DashboardService(session=service.session, predictions=service).prediction_history()


@router.post("/train/{symbol}")
async def train_predictions(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    return await service.train(symbol, exchange=exchange)


@router.get("/intraday/{symbol}")
async def intraday_prediction(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    return await service.predict_intraday(symbol, exchange=exchange)


@router.get("/swing/{symbol}")
async def swing_prediction(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    return await service.predict_swing(symbol, exchange=exchange)


@router.get("/{symbol}")
async def combined_prediction(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: PredictionService = Depends(get_prediction_service),
) -> dict:
    return await service.predict_combined(symbol, exchange=exchange)
