"""Stock search and quote schemas."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class StockSearchQuery(BaseModel):
    q: str = Field(min_length=1, max_length=64)
    exchange: str | None = Field(default=None, pattern="^(NSE|BSE)$")


class StockSummary(BaseModel):
    symbol: str
    exchange: str
    name: str
    sector: str | None = None


class HistoricalBar(BaseModel):
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
