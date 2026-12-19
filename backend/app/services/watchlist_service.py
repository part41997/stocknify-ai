"""Personal watchlist persistence with PostgreSQL and a local file fallback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.models.stock import Stock
from app.models.watchlist import Watchlist, WatchlistItem

logger = get_logger(__name__)
DEFAULT_WATCHLIST = "Core"
LOCAL_PATH = Path(__file__).resolve().parents[2] / "data" / "watchlist.json"


class WatchlistService:
    def __init__(self, session: AsyncSession | None = None) -> None:
        self.session = session

    async def list_items(self) -> dict[str, Any]:
        if self.session is not None:
            try:
                items = await self._list_db()
                return {"status": "ok", "storage": "postgresql", "items": items}
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("watchlist_db_read_failed", error=str(exc))
                await self.session.rollback()
        return {"status": "ok", "storage": "local_file", "items": self._read_local()}

    async def add(self, symbol: str, exchange: str = "NSE", name: str | None = None) -> dict[str, Any]:
        symbol = symbol.upper()
        exchange = exchange.upper()
        if self.session is not None:
            try:
                item = await self._add_db(symbol, exchange, name)
                await self.session.commit()
                return {"status": "ok", "storage": "postgresql", "item": item}
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("watchlist_db_write_failed", error=str(exc))
                await self.session.rollback()
        items = self._read_local()
        if not any(row["symbol"] == symbol and row["exchange"] == exchange for row in items):
            items.append({"symbol": symbol, "exchange": exchange, "name": name or symbol, "notes": None})
            self._write_local(items)
        return {"status": "ok", "storage": "local_file", "item": {"symbol": symbol, "exchange": exchange, "name": name or symbol}}

    async def remove(self, symbol: str, exchange: str = "NSE") -> dict[str, Any]:
        symbol = symbol.upper()
        exchange = exchange.upper()
        if self.session is not None:
            try:
                await self._remove_db(symbol, exchange)
                await self.session.commit()
                return {"status": "ok", "storage": "postgresql"}
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("watchlist_db_delete_failed", error=str(exc))
                await self.session.rollback()
        items = [row for row in self._read_local() if not (row["symbol"] == symbol and row["exchange"] == exchange)]
        self._write_local(items)
        return {"status": "ok", "storage": "local_file"}

    async def _list_db(self) -> list[dict[str, Any]]:
        watchlist = await self._get_or_create_watchlist()
        result = await self.session.execute(  # type: ignore[union-attr]
            select(WatchlistItem)
            .options(selectinload(WatchlistItem.stock))
            .where(WatchlistItem.watchlist_id == watchlist.id)
        )
        rows = []
        for item in result.scalars().all():
            rows.append(
                {
                    "symbol": item.stock.symbol,
                    "exchange": item.stock.exchange,
                    "name": item.stock.name,
                    "notes": item.notes,
                }
            )
        return rows

    async def _add_db(self, symbol: str, exchange: str, name: str | None) -> dict[str, Any]:
        watchlist = await self._get_or_create_watchlist()
        stock = await self._get_or_create_stock(symbol, exchange, name)
        existing = await self.session.execute(  # type: ignore[union-attr]
            select(WatchlistItem).where(
                WatchlistItem.watchlist_id == watchlist.id,
                WatchlistItem.stock_id == stock.id,
            )
        )
        if existing.scalar_one_or_none() is None:
            self.session.add(WatchlistItem(watchlist_id=watchlist.id, stock_id=stock.id))  # type: ignore[union-attr]
            await self.session.flush()  # type: ignore[union-attr]
        return {"symbol": stock.symbol, "exchange": stock.exchange, "name": stock.name}

    async def _remove_db(self, symbol: str, exchange: str) -> None:
        watchlist = await self._get_or_create_watchlist()
        stock_result = await self.session.execute(  # type: ignore[union-attr]
            select(Stock).where(Stock.symbol == symbol, Stock.exchange == exchange)
        )
        stock = stock_result.scalar_one_or_none()
        if stock is None:
            return
        item_result = await self.session.execute(  # type: ignore[union-attr]
            select(WatchlistItem).where(
                WatchlistItem.watchlist_id == watchlist.id,
                WatchlistItem.stock_id == stock.id,
            )
        )
        item = item_result.scalar_one_or_none()
        if item is not None:
            await self.session.delete(item)  # type: ignore[union-attr]

    async def _get_or_create_watchlist(self) -> Watchlist:
        result = await self.session.execute(select(Watchlist).where(Watchlist.name == DEFAULT_WATCHLIST))  # type: ignore[union-attr]
        watchlist = result.scalar_one_or_none()
        if watchlist is None:
            watchlist = Watchlist(name=DEFAULT_WATCHLIST, description="Personal Stocknify watchlist")
            self.session.add(watchlist)  # type: ignore[union-attr]
            await self.session.flush()  # type: ignore[union-attr]
        return watchlist

    async def _get_or_create_stock(self, symbol: str, exchange: str, name: str | None) -> Stock:
        result = await self.session.execute(  # type: ignore[union-attr]
            select(Stock).where(Stock.symbol == symbol, Stock.exchange == exchange)
        )
        stock = result.scalar_one_or_none()
        if stock is None:
            stock = Stock(symbol=symbol, exchange=exchange, name=name or symbol)
            self.session.add(stock)  # type: ignore[union-attr]
            await self.session.flush()  # type: ignore[union-attr]
        return stock

    def _read_local(self) -> list[dict[str, Any]]:
        if not LOCAL_PATH.exists():
            return []
        try:
            payload = json.loads(LOCAL_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        return payload if isinstance(payload, list) else []

    def _write_local(self, items: list[dict[str, Any]]) -> None:
        LOCAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        LOCAL_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")
