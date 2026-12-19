"""Stale-data detection for unofficial delayed feeds."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.providers.types import NormalizedCandle
from app.scheduler.calendar import is_trading_day

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def interval_minutes(interval: str) -> int:
    mapping = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "1d": 24 * 60}
    return mapping.get(interval, 24 * 60)


def is_stale(
    candles: list[NormalizedCandle],
    *,
    interval: str,
    now: datetime | None = None,
    daily_stale_days: int = 4,
    intraday_stale_minutes: int = 20,
) -> bool:
    """Return True when the newest candle is older than the allowed delay."""

    if not candles:
        return True

    current = now or datetime.now(tz=UTC)
    latest = max(candle.timestamp for candle in candles)
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=UTC)

    if interval in {"1d", "1wk", "1mo"}:
        return (current.date() - latest.astimezone(IST).date()) > timedelta(days=daily_stale_days)

    local_now = current.astimezone(IST)
    market_open = local_now.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = local_now.replace(hour=15, minute=30, second=0, microsecond=0)
    in_session = is_trading_day(local_now) and market_open <= local_now <= market_close
    threshold = timedelta(minutes=max(intraday_stale_minutes, interval_minutes(interval) * 3))

    if in_session:
        return current - latest > threshold

    last_session_close = market_close
    if local_now < market_open or local_now.weekday() >= 5:
        days_back = 1
        candidate = local_now - timedelta(days=days_back)
        while candidate.weekday() >= 5:
            candidate -= timedelta(days=1)
        last_session_close = candidate.replace(hour=15, minute=30, second=0, microsecond=0)
    return latest.astimezone(IST) < last_session_close - timedelta(minutes=interval_minutes(interval))
