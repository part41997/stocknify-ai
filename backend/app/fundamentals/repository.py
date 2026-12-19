"""Persist normalized financial results, shareholding, and research reports."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.fundamentals.normalize import apply_derived_metrics, merge_records
from app.fundamentals.types import FinancialRecord, ShareholdingRecord
from app.models.financials import CompanyFundamental, FinancialResult, ShareholdingPattern
from app.models.ops import DataSourceLog
from app.models.research import ResearchReport
from app.models.stock import Stock

UTC = timezone.utc


class FundamentalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_stock(self, symbol: str, exchange: str, name: str | None = None) -> Stock:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is not None:
            return stock
        stock = Stock(symbol=symbol.upper(), exchange=exchange.upper(), name=name or symbol.upper())
        self.session.add(stock)
        await self.session.flush()
        return stock

    async def load_records(self, stock_id: UUID) -> list[FinancialRecord]:
        result = await self.session.execute(
            select(FinancialResult)
            .where(FinancialResult.stock_id == stock_id, FinancialResult.is_latest.is_(True))
            .order_by(FinancialResult.period_end.asc())
        )
        rows = result.scalars().all()
        records: list[FinancialRecord] = []
        stock = await self.session.get(Stock, stock_id)
        for row in rows:
            records.append(_from_orm(row, stock.symbol if stock else "", stock.exchange if stock else "NSE"))
        return records

    async def load_shareholding(self, stock_id: UUID) -> list[ShareholdingRecord]:
        result = await self.session.execute(
            select(ShareholdingPattern)
            .where(ShareholdingPattern.stock_id == stock_id)
            .order_by(ShareholdingPattern.as_of_date.asc())
        )
        stock = await self.session.get(Stock, stock_id)
        return [
            ShareholdingRecord(
                symbol=stock.symbol if stock else "",
                exchange=stock.exchange if stock else "NSE",
                as_of_date=row.as_of_date,
                promoter_holding=row.promoter_pct,
                fii_holding=row.fii_pct,
                dii_holding=row.dii_pct,
                public_holding=row.public_pct,
                source=row.source,
                source_url=row.source_url,
                publication_date=row.publication_date,
            )
            for row in result.scalars().all()
        ]

    async def save_records(self, stock_id: UUID, records: list[FinancialRecord]) -> int:
        written = 0
        for record in records:
            apply_derived_metrics(record)
            current = await self._latest_result(stock_id, record)
            if current is not None:
                existing = _from_orm(current, record.symbol, record.exchange)
                record = merge_records(existing, record)
                if _same_numbers(existing, record):
                    continue
                current.is_latest = False
                version = current.version + 1
            else:
                version = 1
            self.session.add(_to_orm(stock_id, record, version=version))
            written += 1
        await self.session.flush()
        return written

    async def save_shareholding(self, stock_id: UUID, rows: list[ShareholdingRecord]) -> int:
        written = 0
        for row in rows:
            result = await self.session.execute(
                select(ShareholdingPattern).where(
                    ShareholdingPattern.stock_id == stock_id,
                    ShareholdingPattern.as_of_date == row.as_of_date,
                )
            )
            current = result.scalar_one_or_none()
            if current is None:
                current = ShareholdingPattern(stock_id=stock_id, as_of_date=row.as_of_date)
                self.session.add(current)
            if row.promoter_holding is not None:
                current.promoter_pct = row.promoter_holding
            if row.fii_holding is not None:
                current.fii_pct = row.fii_holding
            if row.dii_holding is not None:
                current.dii_pct = row.dii_holding
            if row.public_holding is not None:
                current.public_pct = row.public_holding
            current.source = row.source or current.source
            current.source_url = row.source_url or current.source_url
            current.publication_date = row.publication_date or current.publication_date
            current.details = row.raw_payload or current.details
            written += 1
        await self.session.flush()
        return written

    async def save_fundamentals_snapshot(self, stock_id: UUID, records: list[FinancialRecord]) -> None:
        latest_by_type: dict[str, FinancialRecord] = {}
        for record in records:
            current = latest_by_type.get(record.statement_type)
            if current is None or record.period_end >= current.period_end:
                latest_by_type[record.statement_type] = record
        for statement_type, record in latest_by_type.items():
            result = await self.session.execute(
                select(CompanyFundamental).where(
                    CompanyFundamental.stock_id == stock_id,
                    CompanyFundamental.as_of_date == record.period_end,
                    CompanyFundamental.statement_type == statement_type,
                )
            )
            snapshot = result.scalar_one_or_none()
            if snapshot is None:
                snapshot = CompanyFundamental(
                    stock_id=stock_id,
                    as_of_date=record.period_end,
                    statement_type=statement_type,
                )
                self.session.add(snapshot)
            if record.roe is not None:
                snapshot.roe = record.roe
            if record.roce is not None:
                snapshot.roce = record.roce
            if record.eps is not None:
                snapshot.eps_ttm = record.eps
            snapshot.extras = {"source": record.source, "source_url": record.source_url}
        await self.session.flush()

    async def save_report(self, stock_id: UUID, analysis: dict) -> None:
        self.session.add(
            ResearchReport(
                stock_id=stock_id,
                title=f"{analysis.get('symbol')} fundamental analysis",
                report_type="fundamental",
                summary="; ".join(analysis.get("financial_strengths") or [])[:2000] or None,
                content=analysis,
                generated_at=datetime.now(tz=UTC),
            )
        )
        await self.session.flush()

    async def log_collection(
        self,
        *,
        source_name: str,
        operation: str,
        status: str,
        stock_id: UUID | None,
        fetched: int,
        written: int,
        error_message: str | None = None,
        meta: dict | None = None,
    ) -> None:
        now = datetime.now(tz=UTC)
        self.session.add(
            DataSourceLog(
                source_name=source_name,
                operation=operation,
                status=status,
                stock_id=stock_id,
                records_fetched=fetched,
                records_written=written,
                started_at=now,
                finished_at=now,
                error_message=error_message,
                request_meta=meta,
            )
        )
        await self.session.flush()

    async def _latest_result(self, stock_id: UUID, record: FinancialRecord) -> FinancialResult | None:
        result = await self.session.execute(
            select(FinancialResult).where(
                FinancialResult.stock_id == stock_id,
                FinancialResult.period_end == record.period_end,
                FinancialResult.period_type == record.period_type,
                FinancialResult.statement_type == record.statement_type,
                FinancialResult.is_latest.is_(True),
            )
        )
        return result.scalar_one_or_none()


def _from_orm(row: FinancialResult, symbol: str, exchange: str) -> FinancialRecord:
    record = FinancialRecord(
        symbol=symbol,
        exchange=exchange,
        period_end=row.period_end,
        period_type=row.period_type,
        fiscal_year=row.fiscal_year,
        fiscal_quarter=row.fiscal_quarter,
        statement_type=row.statement_type,
        revenue=row.revenue,
        operating_income=row.operating_profit,
        ebitda=row.ebitda,
        net_profit=row.net_income,
        eps=row.eps,
        total_assets=row.total_assets,
        total_liabilities=row.total_liabilities,
        debt=row.total_debt,
        cash_flow=row.cash_flow,
        operating_margin=row.operating_margin,
        net_profit_margin=row.net_profit_margin,
        roe=row.roe,
        roce=row.roce,
        source=row.source,
        source_url=row.source_url,
        publication_date=row.publication_date,
        filed_at=row.filed_at,
        raw_payload=row.raw_payload or {},
    )
    record.refresh_missing_fields()
    return record


def _to_orm(stock_id: UUID, record: FinancialRecord, *, version: int) -> FinancialResult:
    return FinancialResult(
        stock_id=stock_id,
        period_end=record.period_end,
        period_type=record.period_type,
        fiscal_year=record.fiscal_year,
        fiscal_quarter=record.fiscal_quarter,
        statement_type=record.statement_type,
        version=version,
        is_latest=True,
        revenue=record.revenue,
        operating_profit=record.operating_income,
        net_income=record.net_profit,
        eps=record.eps,
        ebitda=record.ebitda,
        operating_margin=record.operating_margin,
        net_profit_margin=record.net_profit_margin,
        total_assets=record.total_assets,
        total_liabilities=record.total_liabilities,
        total_debt=record.debt,
        cash_flow=record.cash_flow,
        roe=record.roe,
        roce=record.roce,
        raw_payload=record.raw_payload,
        source=record.source,
        source_url=record.source_url,
        filed_at=record.filed_at,
        publication_date=record.publication_date,
    )


def _same_numbers(left: FinancialRecord, right: FinancialRecord) -> bool:
    fields = (
        "revenue",
        "operating_income",
        "ebitda",
        "net_profit",
        "eps",
        "debt",
        "cash_flow",
        "total_assets",
        "total_liabilities",
    )
    return all(getattr(left, field) == getattr(right, field) for field in fields)
