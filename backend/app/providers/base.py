"""Market data provider interface."""

from abc import ABC, abstractmethod
from datetime import date

from app.providers.types import CandleBatch, StockInfo, StockSearchHit


class MarketDataProvider(ABC):
    """Abstraction over unofficial or official market-data sources."""

    name: str
    disclaimer: str

    @abstractmethod
    def search_stock(self, query: str, exchange: str | None = None) -> list[StockSearchHit]:
        """Search listings by company name or symbol."""

    @abstractmethod
    def get_historical_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        """Download historical candles. Daily data uses interval='1d'."""

    @abstractmethod
    def get_intraday_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "5m",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        """Download intraday candles such as 5m or 15m where the provider has them."""

    @abstractmethod
    def get_stock_info(self, symbol: str, exchange: str = "NSE") -> StockInfo:
        """Resolve a listing and return normalized metadata."""

    @abstractmethod
    def get_market_indices(
        self,
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, CandleBatch]:
        """Download NIFTY 50 and sector index candles."""
