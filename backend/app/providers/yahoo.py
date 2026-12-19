"""Yahoo Finance provider. This is an unofficial, delayed data interface."""

from dataclasses import replace
from datetime import date, datetime, timezone

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.providers.base import MarketDataProvider
from app.providers.exceptions import ProviderError, ProviderNotFoundError
from app.providers.normalize import normalize_history_frame
from app.providers.quality import is_stale
from app.providers.rate_limit import RateLimiter
from app.providers.retry import retry_with_backoff
from app.providers.tickers import (
    INDEX_UNIVERSE,
    exchange_from_yahoo,
    resolve_yahoo_ticker,
    split_yahoo_ticker,
)
from app.providers.types import YAHOO_DISCLAIMER, CandleBatch, StockInfo, StockSearchHit
from app.providers.yahoo_client import YahooClient, YFinanceClient

logger = get_logger(__name__)
UTC = timezone.utc

DAILY_INTERVALS = {"1d", "1wk", "1mo"}
INTRADAY_INTERVALS = {"1m", "5m", "15m", "30m", "1h"}


class YahooFinanceProvider(MarketDataProvider):
    name = "yahoo"
    disclaimer = YAHOO_DISCLAIMER

    def __init__(
        self,
        client: YahooClient | None = None,
        settings: Settings | None = None,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or YFinanceClient()
        self.rate_limiter = rate_limiter or RateLimiter(self.settings.market_data_rate_limit_seconds)

    def search_stock(self, query: str, exchange: str | None = None) -> list[StockSearchHit]:
        quotes = self._call(lambda: self.client.search(query))
        hits: list[StockSearchHit] = []
        for quote in quotes:
            provider_symbol = str(quote.get("symbol") or "").upper()
            resolved_exchange = exchange_from_yahoo(quote.get("exchange"), provider_symbol)
            if resolved_exchange is None:
                continue
            if exchange and resolved_exchange != exchange.upper():
                continue
            quote_type = str(quote.get("quoteType") or "EQUITY").upper()
            if quote_type not in {"EQUITY", "INDEX"}:
                continue
            symbol, _ = split_yahoo_ticker(provider_symbol)
            hits.append(
                StockSearchHit(
                    symbol=symbol,
                    exchange=resolved_exchange,
                    name=str(quote.get("longname") or quote.get("shortname") or symbol),
                    provider_symbol=provider_symbol,
                    instrument_type="index" if quote_type == "INDEX" or provider_symbol.startswith("^") else "equity",
                    sector=quote.get("sector"),
                )
            )
        return hits

    def get_historical_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        if interval not in DAILY_INTERVALS:
            raise ProviderError(f"Unsupported historical interval: {interval}")
        return self._download(symbol, exchange, interval=interval, start=start, end=end)

    def get_intraday_prices(
        self,
        symbol: str,
        exchange: str = "NSE",
        *,
        interval: str = "5m",
        start: date | None = None,
        end: date | None = None,
    ) -> CandleBatch:
        if interval not in INTRADAY_INTERVALS:
            raise ProviderError(f"Unsupported intraday interval: {interval}")
        return self._download(symbol, exchange, interval=interval, start=start, end=end)

    def get_stock_info(self, symbol: str, exchange: str = "NSE") -> StockInfo:
        ticker = resolve_yahoo_ticker(symbol, exchange)
        payload = self._call(lambda: self.client.info(ticker))
        if not payload or not any(payload.get(key) for key in ("symbol", "shortName", "longName")):
            hits = self.search_stock(symbol, exchange)
            if not hits:
                raise ProviderNotFoundError(f"Unable to resolve {symbol} on {exchange}")
            hit = hits[0]
            return StockInfo(
                symbol=hit.symbol,
                exchange=hit.exchange,
                name=hit.name,
                provider_symbol=hit.provider_symbol,
                instrument_type=hit.instrument_type,
                sector=hit.sector,
                provider=self.name,
                retrieved_at=datetime.now(tz=UTC),
            )

        resolved_symbol, resolved_exchange = split_yahoo_ticker(str(payload.get("symbol") or ticker))
        return StockInfo(
            symbol=resolved_symbol,
            exchange=exchange.upper() if exchange else resolved_exchange,
            name=str(payload.get("longName") or payload.get("shortName") or resolved_symbol),
            provider_symbol=ticker,
            instrument_type="index" if ticker.startswith("^") else "equity",
            sector=payload.get("sector"),
            industry=payload.get("industry"),
            currency=payload.get("currency"),
            provider=self.name,
            retrieved_at=datetime.now(tz=UTC),
        )

    def get_market_indices(
        self,
        *,
        interval: str = "1d",
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, CandleBatch]:
        results: dict[str, CandleBatch] = {}
        for code, meta in INDEX_UNIVERSE.items():
            try:
                if interval in INTRADAY_INTERVALS:
                    batch = self.get_intraday_prices(code, meta["exchange"], interval=interval, start=start, end=end)
                else:
                    batch = self.get_historical_prices(code, meta["exchange"], interval=interval, start=start, end=end)
                results[code] = batch
            except ProviderError as exc:
                logger.warning("index_download_failed", index=code, error=str(exc))
                results[code] = CandleBatch(
                    candles=[],
                    provider=self.name,
                    retrieved_at=datetime.now(tz=UTC),
                    quality_status="missing",
                    notes=[str(exc)],
                )
        return results

    def _download(
        self,
        symbol: str,
        exchange: str,
        *,
        interval: str,
        start: date | None,
        end: date | None,
    ) -> CandleBatch:
        ticker = resolve_yahoo_ticker(symbol, exchange)
        retrieved_at = datetime.now(tz=UTC)
        frame = self._call(lambda: self.client.history(ticker, interval=interval, start=start, end=end))
        resolved_symbol, resolved_exchange = split_yahoo_ticker(ticker)
        instrument_type = "index" if ticker.startswith("^") or symbol.upper() in INDEX_UNIVERSE else "equity"
        candles, skipped = normalize_history_frame(
            frame,
            symbol=resolved_symbol,
            exchange=exchange.upper() if exchange else resolved_exchange,
            interval=interval,
            provider=self.name,
            retrieved_at=retrieved_at,
            instrument_type=instrument_type,
        )
        stale = is_stale(
            candles,
            interval=interval,
            daily_stale_days=self.settings.market_data_daily_stale_days,
            intraday_stale_minutes=self.settings.market_data_intraday_stale_minutes,
        )
        if stale and candles:
            candles = [replace(candle, quality_status="stale") for candle in candles]
        if not candles:
            quality = "missing"
        elif skipped:
            quality = "partial"
        elif stale:
            quality = "stale"
        else:
            quality = "complete"

        notes = [self.disclaimer]
        if skipped:
            notes.append(f"Skipped {skipped} incomplete candles; missing bars were not fabricated.")
        if stale:
            notes.append("Latest available candle is stale relative to the expected session.")

        return CandleBatch(
            candles=candles,
            provider=self.name,
            retrieved_at=retrieved_at,
            quality_status=quality,
            skipped_incomplete=skipped,
            is_stale=stale,
            notes=notes,
        )

    def _call(self, operation):
        def wrapped():
            self.rate_limiter.wait()
            return operation()

        try:
            return retry_with_backoff(
                wrapped,
                retries=self.settings.market_data_max_retries,
                base_seconds=self.settings.market_data_retry_base_seconds,
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(str(exc)) from exc
