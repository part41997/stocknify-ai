"""Safe numeric helpers. Missing inputs produce missing outputs."""

from decimal import Decimal, InvalidOperation
from typing import Any


TWOPLACES = Decimal("0.01")
FOURPLACES = Decimal("0.0001")
HUNDRED = Decimal("100")


def parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    try:
        import pandas as pd

        if pd.isna(value):
            return None
    except Exception:  # noqa: BLE001
        pass
    if isinstance(value, Decimal):
        if value.is_nan():
            return None
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip()
    if not text or text.lower() in {"na", "n/a", "nan", "none", "-", "--", "null"}:
        return None
    cleaned = (
        text.replace(",", "")
        .replace("₹", "")
        .replace("rs.", "")
        .replace("rs", "")
        .replace("%", "")
        .replace("(", "-")
        .replace(")", "")
        .strip()
    )
    if cleaned.endswith("-"):
        cleaned = f"-{cleaned[:-1]}"
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


def safe_div(numerator: Decimal | None, denominator: Decimal | None) -> Decimal | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def growth_pct(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    """Return percent change. Missing values or a zero base stay missing."""

    if current is None or previous is None or previous == 0:
        return None
    return ((current - previous) / abs(previous)) * HUNDRED


def margin_pct(part: Decimal | None, whole: Decimal | None) -> Decimal | None:
    ratio = safe_div(part, whole)
    if ratio is None:
        return None
    return ratio * HUNDRED


def as_percent(value: Decimal | None) -> Decimal | None:
    """Keep uploaded ratios as percents. Values between -1 and 1 are treated as fractions."""

    if value is None:
        return None
    if abs(value) <= 1:
        return value * HUNDRED
    return value


def quantize_money(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(TWOPLACES)


def quantize_ratio(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(FOURPLACES)
