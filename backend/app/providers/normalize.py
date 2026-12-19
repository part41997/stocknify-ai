"""Normalize provider frames into UTC candles without fabricating gaps."""

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from app.providers.types import NormalizedCandle

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _to_utc(timestamp: Any) -> datetime | None:
    if timestamp is None or pd.isna(timestamp):
        return None
    ts = pd.Timestamp(timestamp)
    if ts.tzinfo is None:
        ts = ts.tz_localize(IST)
    return ts.tz_convert(UTC).to_pydatetime()


def normalize_history_frame(
    frame: pd.DataFrame,
    *,
    symbol: str,
    exchange: str,
    interval: str,
    provider: str,
    retrieved_at: datetime,
    instrument_type: str = "equity",
) -> tuple[list[NormalizedCandle], int]:
    """Convert a provider OHLCV frame. Incomplete rows are skipped, never filled."""

    if frame is None or frame.empty:
        return [], 0

    candles: list[NormalizedCandle] = []
    skipped = 0
    working = frame.copy()
    working.columns = [str(column).strip().title() for column in working.columns]

    for index, row in working.iterrows():
        source_timestamp = _to_utc(index)
        open_ = _to_decimal(row.get("Open"))
        high = _to_decimal(row.get("High"))
        low = _to_decimal(row.get("Low"))
        close = _to_decimal(row.get("Close"))
        volume_raw = row.get("Volume")
        adjusted = _to_decimal(row.get("Adj Close"))

        if source_timestamp is None or None in {open_, high, low, close}:
            skipped += 1
            continue
        if volume_raw is None or pd.isna(volume_raw):
            skipped += 1
            continue

        candles.append(
            NormalizedCandle(
                symbol=symbol.upper(),
                exchange=exchange.upper(),
                interval=interval,
                timestamp=source_timestamp,
                trade_date=source_timestamp.astimezone(IST).date(),
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=int(volume_raw),
                adjusted_close=adjusted,
                source_timestamp=source_timestamp,
                retrieved_at=retrieved_at,
                provider=provider,
                quality_status="complete",
                instrument_type=instrument_type,
            )
        )

    candles.sort(key=lambda item: item.timestamp)
    return candles, skipped
