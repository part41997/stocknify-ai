"""Normalized provider payloads."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


YAHOO_DISCLAIMER = (
    "Yahoo Finance is an unofficial data interface. "
    "Quotes and candles are not guaranteed to be real-time, complete, or error-free."
)


@dataclass(frozen=True)
class StockSearchHit:
    symbol: str
    exchange: str
    name: str
    provider_symbol: str
    instrument_type: str = "equity"
    sector: str | None = None


@dataclass(frozen=True)
class StockInfo:
    symbol: str
    exchange: str
    name: str
    provider_symbol: str
    instrument_type: str = "equity"
    sector: str | None = None
    industry: str | None = None
    currency: str | None = None
    provider: str = "yahoo"
    retrieved_at: datetime | None = None
    disclaimer: str = YAHOO_DISCLAIMER


@dataclass(frozen=True)
class NormalizedCandle:
    symbol: str
    exchange: str
    interval: str
    timestamp: datetime
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source_timestamp: datetime
    retrieved_at: datetime
    provider: str
    quality_status: str
    adjusted_close: Decimal | None = None
    instrument_type: str = "equity"


@dataclass
class CandleBatch:
    candles: list[NormalizedCandle]
    provider: str
    retrieved_at: datetime
    quality_status: str
    skipped_incomplete: int = 0
    is_stale: bool = False
    disclaimer: str = YAHOO_DISCLAIMER
    notes: list[str] = field(default_factory=list)
