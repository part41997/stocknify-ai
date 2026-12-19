"""Rules for writing candles without replacing good history with incomplete data."""

from app.providers.types import NormalizedCandle


def should_persist(candle: NormalizedCandle) -> bool:
    """Write complete OHLCV candles, including stale ones. Missing bars are never invented."""

    return candle.quality_status in {"complete", "stale"}


def should_overwrite(existing_quality: str | None, incoming: NormalizedCandle) -> bool:
    """Keep a stored complete candle when the new payload is incomplete."""

    if not should_persist(incoming):
        return False
    if existing_quality == "complete" and incoming.quality_status != "complete":
        return False
    return True
