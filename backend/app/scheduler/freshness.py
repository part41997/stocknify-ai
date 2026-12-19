"""Label unofficial market data without calling it live."""

from __future__ import annotations

from typing import Any

from app.providers.types import YAHOO_DISCLAIMER


def data_label(*, quality_status: str | None = None, is_stale: bool = False, available: bool = True) -> str:
    if not available or quality_status in {None, "missing"}:
        return "unavailable"
    if is_stale or quality_status == "stale":
        return "stale"
    return "delayed"


def freshness_payload(
    *,
    provider: str = "yahoo",
    quality_status: str | None = None,
    is_stale: bool = False,
    available: bool = True,
    latest_timestamp: str | None = None,
    candle_count: int | None = None,
    disclaimer: str | None = None,
) -> dict[str, Any]:
    label = data_label(quality_status=quality_status, is_stale=is_stale, available=available)
    return {
        "provider": provider,
        "quality_status": quality_status,
        "is_stale": bool(is_stale or label == "stale"),
        "data_label": label,
        "live": False,
        "latest_timestamp": latest_timestamp,
        "candle_count": candle_count,
        "disclaimer": disclaimer or YAHOO_DISCLAIMER,
    }
