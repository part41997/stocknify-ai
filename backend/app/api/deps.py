"""FastAPI dependency providers."""

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.services.dashboard_service import DashboardService
from app.services.financial_service import FinancialService
from app.services.health_service import HealthService
from app.services.market_service import MarketService
from app.services.watchlist_service import WatchlistService
from app.services.news_service import NewsService
from app.services.ollama_service import OllamaService
from app.services.prediction_service import PredictionService
from app.services.research_service import ResearchService
from app.services.sentiment_service import SentimentService
from app.services.stock_service import StockService
from app.services.technical_service import TechnicalService
from app.providers.registry import get_provider


def settings_dep() -> Settings:
    return get_settings()


async def db_session_dep() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_db_session():
        yield session


def get_ollama_service(settings: Settings = Depends(settings_dep)) -> OllamaService:
    return OllamaService(settings)


def get_health_service(
    settings: Settings = Depends(settings_dep),
    ollama_service: OllamaService = Depends(get_ollama_service),
) -> HealthService:
    return HealthService(settings, ollama_service)


def get_stock_service(session: AsyncSession = Depends(db_session_dep)) -> StockService:
    return StockService(session=session, provider=get_provider())


def get_market_service(session: AsyncSession = Depends(db_session_dep)) -> MarketService:
    return MarketService(session=session, provider=get_provider())


def get_financial_service(session: AsyncSession = Depends(db_session_dep)) -> FinancialService:
    return FinancialService(session=session)


def get_news_service(
    session: AsyncSession = Depends(db_session_dep),
    ollama_service: OllamaService = Depends(get_ollama_service),
) -> NewsService:
    return NewsService(session=session, ollama=ollama_service)


def get_sentiment_service(
    session: AsyncSession = Depends(db_session_dep),
    ollama_service: OllamaService = Depends(get_ollama_service),
) -> SentimentService:
    return SentimentService(session=session, ollama=ollama_service)


def get_technical_service(session: AsyncSession = Depends(db_session_dep)) -> TechnicalService:
    return TechnicalService(session=session, provider=get_provider())


def get_prediction_service(session: AsyncSession = Depends(db_session_dep)) -> PredictionService:
    return PredictionService(session=session, provider=get_provider())


def get_watchlist_service(session: AsyncSession = Depends(db_session_dep)) -> WatchlistService:
    return WatchlistService(session=session)


def get_dashboard_service(session: AsyncSession = Depends(db_session_dep)) -> DashboardService:
    market = MarketService(session=session, provider=get_provider())
    technical = TechnicalService(session=session, provider=get_provider())
    predictions = PredictionService(session=session, provider=get_provider())
    watchlist = WatchlistService(session=session)
    return DashboardService(
        session=session,
        market=market,
        technical=technical,
        predictions=predictions,
        watchlist=watchlist,
    )


def get_research_service(
    session: AsyncSession = Depends(db_session_dep),
    ollama_service: OllamaService = Depends(get_ollama_service),
) -> ResearchService:
    return ResearchService(session=session, ollama=ollama_service)
