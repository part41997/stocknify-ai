"""Detect Indian quarterly and annual reporting periods."""

from datetime import date, datetime
from typing import Any


QUARTER_BY_MONTH = {6: 1, 9: 2, 12: 3, 3: 4}
DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%d-%b-%Y %H:%M",
    "%d-%b-%Y %H:%M:%S",
    "%d %b %Y",
    "%b %d %Y %I:%M%p",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
)


def parse_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1]
    candidates = [text, text.title(), text.replace("-", " ").title().replace(" ", "-")]
    for candidate in candidates:
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def parse_datetime(value: Any) -> datetime | None:
    parsed = parse_date(value)
    if parsed is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for candidate in (text, text.title()):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return datetime(parsed.year, parsed.month, parsed.day)


def fiscal_year_for(period_end: date) -> int:
    """Indian fiscal year ends in March. FY2027 covers Apr 2026-Mar 2027."""

    return period_end.year + 1 if period_end.month >= 4 else period_end.year


def fiscal_quarter_for(period_end: date) -> int | None:
    return QUARTER_BY_MONTH.get(period_end.month)


def detect_period(
    period_end: date,
    *,
    period_hint: str | None = None,
    start: date | None = None,
) -> tuple[str, int, int | None]:
    hint = (period_hint or "").strip().lower()
    duration_days = (period_end - start).days if start else None
    annual_hint = any(token in hint for token in ("annual", "year", "yearly", "12m", "fy"))
    quarterly_hint = any(token in hint for token in ("quarter", "q1", "q2", "q3", "q4"))

    if duration_days is not None and duration_days >= 300:
        period_type = "annual"
    elif duration_days is not None and 70 <= duration_days <= 110:
        period_type = "quarterly"
    elif annual_hint and not quarterly_hint:
        period_type = "annual"
    else:
        period_type = "quarterly"

    fiscal_year = fiscal_year_for(period_end)
    fiscal_quarter = None if period_type == "annual" else fiscal_quarter_for(period_end)
    return period_type, fiscal_year, fiscal_quarter
