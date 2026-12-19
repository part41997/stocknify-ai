"""Collect, upload, and analyse quarterly financial results."""

import asyncio
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.fundamentals.analysis import analyze_financials
from app.fundamentals.connector import FilingConnector
from app.fundamentals.repository import FundamentalRepository
from app.fundamentals.types import FilingFetchResult
from app.fundamentals.upload import UploadParseError, parse_financial_upload
from app.schemas.common import CapabilityStatus

logger = get_logger(__name__)


class FinancialService:
    def __init__(
        self,
        session: AsyncSession | None = None,
        connector: FilingConnector | None = None,
    ) -> None:
        self.session = session
        self.connector = connector or FilingConnector()

    async def get_quarterly_summary(
        self,
        symbol: str,
        exchange: str = "NSE",
        quarters: int = 8,
    ) -> dict:
        records = []
        holdings = []
        if self.session is not None:
            try:
                repository = FundamentalRepository(self.session)
                stock = await repository.get_or_create_stock(symbol, exchange)
                records = await repository.load_records(stock.id)
                holdings = await repository.load_shareholding(stock.id)
            except (SQLAlchemyError, OSError) as exc:
                logger.warning("financials_db_read_failed", error=str(exc))
                await self.session.rollback()
                records = []
                holdings = []

        fetch_meta = None
        if not records:
            fetched = await asyncio.to_thread(self.connector.fetch, symbol, exchange)
            records = fetched.records
            holdings = fetched.shareholding or holdings
            fetch_meta = {
                "sources": fetched.sources,
                "errors": fetched.errors,
                "upload_required": fetched.upload_required,
            }
            if self.session is not None and records:
                try:
                    await self._persist(symbol, exchange, fetched, operation="collect_financials")
                except AppError:
                    logger.warning("financials_read_persist_skipped", symbol=symbol)

        analysis = analyze_financials(symbol, records, holdings, exchange=exchange, quarters=quarters)
        if fetch_meta:
            analysis["retrieval"] = fetch_meta
        if not records:
            analysis["upload_required"] = True
            analysis["important_risks"] = list(analysis.get("important_risks") or []) + [
                "Automatic filing retrieval did not return usable financial numbers. Upload a CSV or XLSX file."
            ]
        return analysis

    async def collect(self, symbol: str, exchange: str = "NSE") -> dict:
        fetched = await asyncio.to_thread(self.connector.fetch, symbol, exchange)
        persisted = False
        if self.session is not None:
            persisted = await self._persist(symbol, exchange, fetched, operation="collect_financials")
        analysis = analyze_financials(
            symbol,
            fetched.records,
            fetched.shareholding,
            exchange=exchange,
        )
        analysis["retrieval"] = {
            "sources": fetched.sources,
            "errors": fetched.errors,
            "upload_required": fetched.upload_required,
            "persisted": persisted,
        }
        return analysis

    async def upload(
        self,
        symbol: str,
        filename: str,
        content: bytes,
        exchange: str = "NSE",
    ) -> dict:
        try:
            records, holdings = parse_financial_upload(
                filename,
                content,
                default_symbol=symbol,
                default_exchange=exchange,
            )
        except UploadParseError as exc:
            raise AppError(str(exc), status_code=400, code="invalid_upload") from exc

        fetched = FilingFetchResult(
            records=records,
            shareholding=holdings,
            sources=[{"kind": "manual_upload", "filename": filename}],
            errors=[],
            upload_required=False,
        )
        persisted = False
        if self.session is not None:
            try:
                persisted = await self._persist(symbol, exchange, fetched, operation="upload_financials")
            except AppError:
                persisted = False
        analysis = analyze_financials(symbol, records, holdings, exchange=exchange)
        analysis["retrieval"] = {
            "sources": fetched.sources,
            "errors": [],
            "upload_required": False,
            "persisted": persisted,
            "rows": len(records),
        }
        return analysis

    def capability(self) -> CapabilityStatus:
        return CapabilityStatus(
            capability="quarterly_financials",
            status="ready",
            message=(
                "Collects NSE/BSE public filings, accepts CSV/XLSX uploads, "
                "and analyses standalone and consolidated results separately. "
                "Missing financial values are never invented."
            ),
        )

    async def _persist(
        self,
        symbol: str,
        exchange: str,
        fetched: FilingFetchResult,
        *,
        operation: str,
    ) -> bool:
        if self.session is None:
            return False
        repository = FundamentalRepository(self.session)
        try:
            stock = await repository.get_or_create_stock(symbol, exchange)
            written = await repository.save_records(stock.id, fetched.records)
            written += await repository.save_shareholding(stock.id, fetched.shareholding)
            stored = await repository.load_records(stock.id)
            await repository.save_fundamentals_snapshot(stock.id, stored)
            analysis = analyze_financials(symbol, stored, await repository.load_shareholding(stock.id), exchange=exchange)
            await repository.save_report(stock.id, analysis)
            await repository.log_collection(
                source_name="filings",
                operation=operation,
                status="complete" if written else "partial",
                stock_id=stock.id,
                fetched=len(fetched.records),
                written=written,
                error_message="; ".join(fetched.errors) or None,
                meta={"sources": fetched.sources, "upload_required": fetched.upload_required},
            )
            await self.session.commit()
            return True
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("financials_persist_failed", error=str(exc))
            await self.session.rollback()
            if operation != "collect_financials_read":
                raise AppError(
                    "PostgreSQL is required to persist financial filings.",
                    status_code=503,
                    code="database_unavailable",
                ) from exc
            return False
