"""Thin wrapper around yfinance so tests can substitute a fake client."""

from datetime import date
from typing import Any, Protocol

import pandas as pd
import yfinance as yf


class YahooClient(Protocol):
    def search(self, query: str) -> list[dict[str, Any]]:
        ...

    def history(
        self,
        ticker: str,
        *,
        interval: str,
        start: date | None = None,
        end: date | None = None,
    ) -> pd.DataFrame:
        ...

    def info(self, ticker: str) -> dict[str, Any]:
        ...


class YFinanceClient:
    """Unofficial Yahoo Finance client. Data is delayed and not guaranteed."""

    def search(self, query: str) -> list[dict[str, Any]]:
        results = yf.Search(query, max_results=10, news_count=0, lists_count=0)
        quotes = getattr(results, "quotes", None) or []
        return list(quotes)

    def history(
        self,
        ticker: str,
        *,
        interval: str,
        start: date | None = None,
        end: date | None = None,
    ) -> pd.DataFrame:
        instrument = yf.Ticker(ticker)
        kwargs: dict[str, Any] = {"interval": interval, "auto_adjust": False, "actions": False}
        if start or end:
            if start:
                kwargs["start"] = start.isoformat()
            if end:
                kwargs["end"] = end.isoformat()
        elif interval in {"5m", "15m", "30m", "1h"}:
            kwargs["period"] = "60d" if interval != "5m" else "30d"
        else:
            kwargs["period"] = "2y"
        frame = instrument.history(**kwargs)
        return frame if frame is not None else pd.DataFrame()

    def info(self, ticker: str) -> dict[str, Any]:
        instrument = yf.Ticker(ticker)
        payload = instrument.info or {}
        return dict(payload)
