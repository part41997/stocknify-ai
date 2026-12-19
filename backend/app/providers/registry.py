"""Provider factory."""

from app.core.config import get_settings
from app.providers.base import MarketDataProvider
from app.providers.yahoo import YahooFinanceProvider


def get_provider(name: str | None = None) -> MarketDataProvider:
    provider_name = (name or get_settings().market_data_provider).lower()
    if provider_name == "yahoo":
        return YahooFinanceProvider()
    raise ValueError(f"Unsupported market data provider: {provider_name}")
