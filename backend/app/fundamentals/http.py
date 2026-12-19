"""HTTP helper for official NSE/BSE filing pages."""

from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.providers.exceptions import ProviderError
from app.providers.rate_limit import RateLimiter
from app.providers.retry import retry_with_backoff

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


class FilingHttpClient(Protocol):
    def get_json(self, url: str, *, headers: dict[str, str] | None = None) -> Any:
        ...

    def get_text(self, url: str, *, headers: dict[str, str] | None = None) -> str:
        ...

    def warmup(self, url: str) -> None:
        ...


class HttpxFilingClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.rate_limiter = RateLimiter(self.settings.filing_rate_limit_seconds)
        self._client = httpx.Client(timeout=self.settings.filing_timeout_seconds, follow_redirects=True)

    def warmup(self, url: str) -> None:
        self.rate_limiter.wait()
        self._client.get(url, headers=BROWSER_HEADERS)

    def get_json(self, url: str, *, headers: dict[str, str] | None = None) -> Any:
        def operation() -> Any:
            self.rate_limiter.wait()
            merged = {**BROWSER_HEADERS, **(headers or {})}
            response = self._client.get(url, headers=merged)
            _raise_for_status(response)
            return response.json()

        return _retry_filing(
            operation,
            retries=self.settings.filing_max_retries,
            base_seconds=self.settings.filing_retry_base_seconds,
        )

    def get_text(self, url: str, *, headers: dict[str, str] | None = None) -> str:
        def operation() -> str:
            self.rate_limiter.wait()
            merged = {**BROWSER_HEADERS, **(headers or {})}
            response = self._client.get(url, headers=merged)
            _raise_for_status(response)
            return response.text

        return _retry_filing(
            operation,
            retries=self.settings.filing_max_retries,
            base_seconds=self.settings.filing_retry_base_seconds,
        )


class FilingClientError(Exception):
    """Non-retryable filing HTTP error such as HTTP 404."""


def _raise_for_status(response: httpx.Response) -> None:
    if 400 <= response.status_code < 500:
        raise FilingClientError(f"HTTP {response.status_code} for {response.request.url}")
    response.raise_for_status()


def _retry_filing(operation, *, retries: int, base_seconds: float):
    try:
        return retry_with_backoff(
            operation,
            retries=retries,
            base_seconds=base_seconds,
            retry_on=(httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError),
        )
    except ProviderError:
        raise
