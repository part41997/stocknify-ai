"""In-memory fakes for provider and persistence tests."""

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from app.providers.base import MarketDataProvider
from app.providers.persistence import should_overwrite, should_persist
from app.providers.types import CandleBatch, NormalizedCandle, StockInfo, StockSearchHit

UTC = timezone.utc


class FakeProvider(MarketDataProvider):
    name = "fake"
    disclaimer = "fake provider"

    def __init__(self) -> None:
        self.search_hits = [
            StockSearchHit(
                symbol="RELIANCE",
                exchange="NSE",
                name="Reliance Industries",
                provider_symbol="RELIANCE.NS",
            )
        ]
        self.info = StockInfo(
            symbol="RELIANCE",
            exchange="NSE",
            name="Reliance Industries",
            provider_symbol="RELIANCE.NS",
        )
        now = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
        self.daily = CandleBatch(
            candles=[
                NormalizedCandle(
                    symbol="RELIANCE",
                    exchange="NSE",
                    interval="1d",
                    timestamp=now,
                    trade_date=now.date(),
                    open=Decimal("100"),
                    high=Decimal("110"),
                    low=Decimal("99"),
                    close=Decimal("108"),
                    volume=1000,
                    source_timestamp=now,
                    retrieved_at=now,
                    provider="fake",
                    quality_status="complete",
                )
            ],
            provider="fake",
            retrieved_at=now,
            quality_status="complete",
        )
        self.intraday = CandleBatch(
            candles=[
                NormalizedCandle(
                    symbol="RELIANCE",
                    exchange="NSE",
                    interval="5m",
                    timestamp=now,
                    trade_date=now.date(),
                    open=Decimal("108"),
                    high=Decimal("109"),
                    low=Decimal("107"),
                    close=Decimal("108.5"),
                    volume=200,
                    source_timestamp=now,
                    retrieved_at=now,
                    provider="fake",
                    quality_status="complete",
                )
            ],
            provider="fake",
            retrieved_at=now,
            quality_status="complete",
        )

    def search_stock(self, query: str, exchange: str | None = None) -> list[StockSearchHit]:
        _ = query
        if exchange:
            return [hit for hit in self.search_hits if hit.exchange == exchange]
        return list(self.search_hits)

    def get_historical_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        _ = (symbol, exchange, interval, start, end)
        return self.daily

    def get_intraday_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "5m",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        _ = (symbol, exchange, start, end)
        batch = self.intraday
        if interval != "5m":
            candles = [
                NormalizedCandle(**{**candle.__dict__, "interval": interval})
                for candle in batch.candles
            ]
            return CandleBatch(
                candles=candles,
                provider=batch.provider,
                retrieved_at=batch.retrieved_at,
                quality_status=batch.quality_status,
            )
        return batch

    def get_stock_info(self, symbol: str, exchange: str = "NSE") -> StockInfo:
        _ = (symbol, exchange)
        return self.info

    def get_market_indices(
        self,
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, CandleBatch]:
        _ = (interval, start, end)
        return {"NIFTY50": self.daily}


class InMemoryMarketRepository:
    def __init__(self) -> None:
        self.stocks: dict[tuple[str, str], dict] = {}
        self.candles: dict[tuple[UUID, str, datetime], NormalizedCandle] = {}
        self.logs: list[dict] = []

    async def get_stock(self, symbol: str, exchange: str):
        return self.stocks.get((symbol.upper(), exchange.upper()))

    async def upsert_stock_from_hit(self, hit: StockSearchHit):
        key = (hit.symbol.upper(), hit.exchange.upper())
        stock = self.stocks.get(key)
        if stock is None:
            stock = {"id": uuid4(), "symbol": hit.symbol, "exchange": hit.exchange, "name": hit.name}
            self.stocks[key] = stock
        return type("Stock", (), stock)

    async def upsert_stock_from_info(self, info: StockInfo):
        return await self.upsert_stock_from_hit(
            StockSearchHit(
                symbol=info.symbol,
                exchange=info.exchange,
                name=info.name,
                provider_symbol=info.provider_symbol,
                instrument_type=info.instrument_type,
                sector=info.sector,
            )
        )

    async def save_candles(self, stock_id: UUID, candles: list[NormalizedCandle]) -> int:
        written = 0
        for candle in candles:
            if not should_persist(candle):
                continue
            key = (stock_id, candle.interval, candle.timestamp)
            existing = self.candles.get(key)
            if existing is not None and not should_overwrite(existing.quality_status, candle):
                continue
            self.candles[key] = candle
            written += 1
        return written

    async def log_collection(self, **kwargs) -> None:
        self.logs.append(kwargs)
