"""Unit tests for market-data collection using mocked provider responses."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock

import pandas as pd
import pytest

from app.core.config import Settings
from app.providers.exceptions import ProviderError
from app.providers.normalize import normalize_history_frame
from app.providers.persistence import should_overwrite, should_persist
from app.providers.quality import is_stale
from app.providers.rate_limit import RateLimiter
from app.providers.retry import retry_with_backoff
from app.providers.tickers import resolve_yahoo_ticker, split_yahoo_ticker
from app.providers.types import NormalizedCandle
from app.providers.yahoo import YahooFinanceProvider
from app.services.collector import MarketDataCollector
from tests.fakes import FakeProvider, InMemoryMarketRepository

UTC = timezone.utc


class FakeYahooClient:
    def __init__(self) -> None:
        self.search_calls = 0
        self.history_calls = 0
        self.fail_times = 0

    def search(self, query: str) -> list[dict]:
        self.search_calls += 1
        _ = query
        return [
            {
                "symbol": "RELIANCE.NS",
                "shortname": "RELIANCE",
                "longname": "Reliance Industries Limited",
                "exchange": "NSI",
                "quoteType": "EQUITY",
            },
            {
                "symbol": "RELIANCE.BO",
                "shortname": "RELIANCE",
                "longname": "Reliance Industries Limited",
                "exchange": "BSE",
                "quoteType": "EQUITY",
            },
            {
                "symbol": "AAPL",
                "shortname": "Apple",
                "exchange": "NMS",
                "quoteType": "EQUITY",
            },
        ]

    def history(self, ticker: str, *, interval: str, start: date | None = None, end: date | None = None) -> pd.DataFrame:
        self.history_calls += 1
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("temporary yahoo failure")
        index = pd.to_datetime(["2026-12-17 09:15:00", "2026-12-17 09:20:00"]).tz_localize("Asia/Kolkata")
        frame = pd.DataFrame(
            {
                "Open": [100.0, None],
                "High": [101.0, 102.0],
                "Low": [99.5, 100.0],
                "Close": [100.5, 101.5],
                "Adj Close": [100.5, 101.5],
                "Volume": [1000, 1100],
            },
            index=index,
        )
        _ = (ticker, interval, start, end)
        return frame

    def info(self, ticker: str) -> dict:
        return {
            "symbol": ticker,
            "longName": "Reliance Industries Limited",
            "shortName": "RELIANCE",
            "sector": "Energy",
            "industry": "Oil & Gas",
            "currency": "INR",
        }


def _settings() -> Settings:
    return Settings(
        market_data_rate_limit_seconds=0,
        market_data_max_retries=3,
        market_data_retry_base_seconds=0,
        market_data_daily_stale_days=4,
        market_data_intraday_stale_minutes=20,
    )


def test_resolve_nse_and_bse_tickers() -> None:
    assert resolve_yahoo_ticker("RELIANCE", "NSE") == "RELIANCE.NS"
    assert resolve_yahoo_ticker("RELIANCE", "BSE") == "RELIANCE.BO"
    assert resolve_yahoo_ticker("NIFTY50") == "^NSEI"
    assert split_yahoo_ticker("TCS.NS") == ("TCS", "NSE")


def test_normalize_skips_incomplete_rows_and_does_not_fabricate() -> None:
    index = pd.to_datetime(["2026-12-16", "2026-12-17"])
    frame = pd.DataFrame(
        {
            "Open": [10.0, None],
            "High": [11.0, 12.0],
            "Low": [9.0, 10.0],
            "Close": [10.5, 11.5],
            "Volume": [100, 200],
        },
        index=index,
    )
    retrieved = datetime(2026, 12, 18, tzinfo=UTC)
    candles, skipped = normalize_history_frame(
        frame,
        symbol="INFY",
        exchange="NSE",
        interval="1d",
        provider="yahoo",
        retrieved_at=retrieved,
    )
    assert skipped == 1
    assert len(candles) == 1
    assert candles[0].close == Decimal("10.5")
    assert candles[0].timestamp.tzinfo is not None
    assert candles[0].source_timestamp == candles[0].timestamp
    assert candles[0].retrieved_at == retrieved


def test_get_stock_info_resolves_nse_listing() -> None:
    provider = YahooFinanceProvider(client=FakeYahooClient(), settings=_settings(), rate_limiter=RateLimiter(0))
    info = provider.get_stock_info("RELIANCE", "NSE")
    assert info.symbol == "RELIANCE"
    assert info.exchange == "NSE"
    assert info.provider_symbol == "RELIANCE.NS"
    assert info.provider == "yahoo"
    assert info.retrieved_at is not None
    assert "unofficial" in info.disclaimer.lower()


def test_search_filters_to_indian_exchanges() -> None:
    provider = YahooFinanceProvider(client=FakeYahooClient(), settings=_settings(), rate_limiter=RateLimiter(0))
    hits = provider.search_stock("Reliance")
    assert {hit.exchange for hit in hits} == {"NSE", "BSE"}
    nse_only = provider.search_stock("Reliance", exchange="NSE")
    assert len(nse_only) == 1
    assert nse_only[0].provider_symbol == "RELIANCE.NS"


def test_historical_and_intraday_download_use_mocked_history() -> None:
    client = FakeYahooClient()
    provider = YahooFinanceProvider(client=client, settings=_settings(), rate_limiter=RateLimiter(0))
    daily = provider.get_historical_prices("RELIANCE", "NSE", interval="1d")
    five = provider.get_intraday_prices("RELIANCE", "NSE", interval="5m")
    fifteen = provider.get_intraday_prices("RELIANCE", "NSE", interval="15m")
    assert daily.skipped_incomplete == 1
    assert len(daily.candles) == 1
    assert daily.disclaimer.startswith("Yahoo Finance is an unofficial")
    assert five.candles[0].interval == "5m"
    assert fifteen.candles[0].interval == "15m"
    assert client.history_calls == 3


def test_provider_retries_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeYahooClient()
    client.fail_times = 2
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda _: None)
    provider = YahooFinanceProvider(client=client, settings=_settings(), rate_limiter=RateLimiter(0))
    batch = provider.get_historical_prices("RELIANCE", "NSE")
    assert len(batch.candles) == 1
    assert client.history_calls == 3


def test_provider_failure_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeYahooClient()
    client.fail_times = 5
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda _: None)
    provider = YahooFinanceProvider(client=client, settings=_settings(), rate_limiter=RateLimiter(0))
    with pytest.raises(ProviderError):
        provider.get_historical_prices("RELIANCE", "NSE")


def test_retry_helper_raises_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda _: None)
    operation = Mock(side_effect=RuntimeError("boom"))
    with pytest.raises(ProviderError):
        retry_with_backoff(operation, retries=3, base_seconds=0)
    assert operation.call_count == 3


def test_stale_detection_for_old_daily_candles() -> None:
    old = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    candle = NormalizedCandle(
        symbol="TCS",
        exchange="NSE",
        interval="1d",
        timestamp=old,
        trade_date=old.date(),
        open=Decimal("1"),
        high=Decimal("1"),
        low=Decimal("1"),
        close=Decimal("1"),
        volume=1,
        source_timestamp=old,
        retrieved_at=old,
        provider="yahoo",
        quality_status="complete",
    )
    now = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    assert is_stale([candle], interval="1d", now=now, daily_stale_days=4) is True
    fresh = NormalizedCandle(**{**candle.__dict__, "timestamp": now - timedelta(days=1), "trade_date": date(2026, 12, 17)})
    assert is_stale([fresh], interval="1d", now=now, daily_stale_days=4) is False


def test_incomplete_response_does_not_overwrite_complete_record() -> None:
    now = datetime(2026, 12, 18, tzinfo=UTC)
    complete = NormalizedCandle(
        symbol="TCS",
        exchange="NSE",
        interval="1d",
        timestamp=now,
        trade_date=now.date(),
        open=Decimal("1"),
        high=Decimal("1"),
        low=Decimal("1"),
        close=Decimal("1"),
        volume=1,
        source_timestamp=now,
        retrieved_at=now,
        provider="yahoo",
        quality_status="complete",
    )
    incomplete = NormalizedCandle(**{**complete.__dict__, "quality_status": "incomplete"})
    stale = NormalizedCandle(**{**complete.__dict__, "quality_status": "stale"})
    assert should_persist(complete) is True
    assert should_persist(stale) is True
    assert should_persist(incomplete) is False
    assert should_overwrite("complete", incomplete) is False
    assert should_overwrite("complete", complete) is True
    assert should_overwrite("complete", stale) is False


@pytest.mark.asyncio
async def test_collector_persists_mocked_provider_data() -> None:
    provider = FakeProvider()
    repository = InMemoryMarketRepository()
    collector = MarketDataCollector(provider, repository)  # type: ignore[arg-type]
    hits = await collector.search_stock("Reliance")
    batch = await collector.collect_historical_prices("RELIANCE", "NSE")
    intra = await collector.collect_intraday_prices("RELIANCE", "NSE", interval="15m")
    indices = await collector.collect_market_indices()
    assert hits[0].symbol == "RELIANCE"
    assert len(batch.candles) == 1
    assert intra.candles[0].interval == "15m"
    assert "NIFTY50" in indices
    assert repository.candles
    assert repository.logs
