"""NSE cash-session status in Asia/Kolkata."""

from datetime import datetime

from app.scheduler.calendar import calendar_status


def market_status(now: datetime | None = None) -> dict:
    return calendar_status(now)
