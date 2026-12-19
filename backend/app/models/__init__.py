"""ORM models for Stocknify AI."""

from app.models.financials import CompanyFundamental, FinancialResult, ShareholdingPattern
from app.models.ml import ModelMetric, ModelVersion
from app.models.news import NewsArticle
from app.models.ops import DataSourceLog, ScheduledJob
from app.models.prediction import Prediction, PredictionFeature, PredictionOutcome
from app.models.price import IntradayPrice, StockPrice
from app.models.research import ResearchJob, ResearchReport
from app.models.sentiment import SentimentAnalysis
from app.models.social import SocialPost
from app.models.stock import Stock
from app.models.technical import TechnicalIndicator
from app.models.user import AppUser
from app.models.watchlist import Watchlist, WatchlistItem

__all__ = [
    "Stock",
    "StockPrice",
    "IntradayPrice",
    "FinancialResult",
    "CompanyFundamental",
    "ShareholdingPattern",
    "NewsArticle",
    "SocialPost",
    "SentimentAnalysis",
    "TechnicalIndicator",
    "ResearchJob",
    "ResearchReport",
    "Prediction",
    "PredictionFeature",
    "PredictionOutcome",
    "ModelVersion",
    "ModelMetric",
    "AppUser",
    "Watchlist",
    "WatchlistItem",
    "DataSourceLog",
    "ScheduledJob",
]
