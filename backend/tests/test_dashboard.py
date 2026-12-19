"""Dashboard helpers that do not require live market data."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.market_status import market_status

IST = ZoneInfo("Asia/Kolkata")


def test_market_status_weekend_is_closed() -> None:
    saturday = datetime(2026, 12, 19, 11, 0, tzinfo=IST)
    payload = market_status(saturday)
    assert payload["status"] == "closed"
    assert payload["is_open"] is False


def test_market_status_weekday_session_is_open() -> None:
    monday = datetime(2026, 12, 21, 11, 0, tzinfo=IST)
    payload = market_status(monday)
    assert payload["status"] == "open"
    assert payload["is_open"] is True
