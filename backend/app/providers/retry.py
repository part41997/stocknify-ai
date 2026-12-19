"""Retry helper with exponential backoff."""

import time
from collections.abc import Callable
from typing import TypeVar

from app.providers.exceptions import ProviderError

T = TypeVar("T")


def retry_with_backoff(
    operation: Callable[[], T],
    *,
    retries: int,
    base_seconds: float,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
) -> T:
    last_error: BaseException | None = None
    for attempt in range(retries):
        try:
            return operation()
        except retry_on as exc:
            last_error = exc
            if attempt == retries - 1:
                break
            time.sleep(base_seconds * (2**attempt))
    raise ProviderError(str(last_error) if last_error else "Provider request failed") from last_error
