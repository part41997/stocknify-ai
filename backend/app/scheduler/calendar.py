"""NSE cash-market calendar in Asia/Kolkata."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)

# NSE equity-segment trading holidays. Weekend observances are listed for completeness.
NSE_HOLIDAYS: dict[date, str] = {
    date(2025, 2, 26): "Mahashivratri",
    date(2025, 3, 14): "Holi",
    date(2025, 3, 31): "Id-Ul-Fitr",
    date(2025, 4, 10): "Mahavir Jayanti",
    date(2025, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti",
    date(2025, 4, 18): "Good Friday",
    date(2025, 5, 1): "Maharashtra Day",
    date(2025, 8, 15): "Independence Day",
    date(2025, 8, 27): "Ganesh Chaturthi",
    date(2025, 10, 2): "Mahatma Gandhi Jayanti",
    date(2025, 10, 21): "Diwali Laxmi Pujan",
    date(2025, 10, 22): "Diwali-Balipratipada",
    date(2025, 11, 5): "Prakash Gurpurb Sri Guru Nanak Dev",
    date(2025, 12, 25): "Christmas",
    date(2026, 1, 26): "Republic Day",
    date(2026, 3, 3): "Holi",
    date(2026, 3, 26): "Shri Ram Navami",
    date(2026, 3, 31): "Shri Mahavir Jayanti",
    date(2026, 4, 3): "Good Friday",
    date(2026, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti",
    date(2026, 5, 1): "Maharashtra Day",
    date(2026, 5, 28): "Bakri Id",
    date(2026, 6, 26): "Muharram",
    date(2026, 9, 14): "Ganesh Chaturthi",
    date(2026, 10, 2): "Mahatma Gandhi Jayanti",
    date(2026, 10, 20): "Dussehra",
    date(2026, 11, 8): "Diwali Laxmi Pujan",
    date(2026, 11, 10): "Diwali-Balipratipada",
    date(2026, 11, 24): "Prakash Gurpurb Sri Guru Nanak Dev",
    date(2026, 12, 25): "Christmas",
}


def now_ist(now: datetime | None = None) -> datetime:
    current = now or datetime.now(tz=IST)
    if current.tzinfo is None:
        return current.replace(tzinfo=IST)
    return current.astimezone(IST)


def holiday_name(day: date) -> str | None:
    return NSE_HOLIDAYS.get(day)


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def is_trading_day(day: date | datetime | None = None) -> bool:
    if isinstance(day, datetime):
        current = now_ist(day).date()
    elif isinstance(day, date):
        current = day
    else:
        current = now_ist().date()
    return not is_weekend(current) and current not in NSE_HOLIDAYS


def session_bounds(day: date) -> tuple[datetime, datetime]:
    open_at = datetime.combine(day, SESSION_OPEN, tzinfo=IST)
    close_at = datetime.combine(day, SESSION_CLOSE, tzinfo=IST)
    return open_at, close_at


def is_market_session(now: datetime | None = None) -> bool:
    current = now_ist(now)
    if not is_trading_day(current):
        return False
    open_at, close_at = session_bounds(current.date())
    return open_at <= current <= close_at


def next_trading_day(day: date | None = None) -> date:
    current = (day or now_ist().date()) + timedelta(days=1)
    while not is_trading_day(current):
        current += timedelta(days=1)
    return current


def add_trading_sessions(day: date, sessions: int) -> date:
    current = day
    remaining = sessions
    while remaining > 0:
        current = next_trading_day(current)
        remaining -= 1
    return current


def calendar_status(now: datetime | None = None) -> dict:
    current = now_ist(now)
    day = current.date()
    holiday = holiday_name(day)
    trading = is_trading_day(current)
    in_session = is_market_session(current)
    if holiday:
        detail = f"NSE holiday: {holiday}."
        state = "holiday"
    elif is_weekend(day):
        detail = "Weekend. NSE cash market is closed."
        state = "closed"
    elif current.time() < SESSION_OPEN:
        detail = "Pre-open. NSE cash session starts at 09:15 IST."
        state = "closed"
    elif current.time() > SESSION_CLOSE:
        detail = "NSE cash session closed at 15:30 IST."
        state = "closed"
    else:
        detail = "NSE cash session is open."
        state = "open"
    upcoming = day if trading and current.time() <= SESSION_CLOSE else next_trading_day(day)
    return {
        "status": state,
        "exchange": "NSE",
        "timezone": "Asia/Kolkata",
        "as_of": current.isoformat(),
        "session_open": "09:15",
        "session_close": "15:30",
        "is_trading_day": trading,
        "is_holiday": holiday is not None,
        "holiday_name": holiday,
        "is_open": in_session,
        "detail": detail,
        "next_trading_day": upcoming.isoformat(),
    }
