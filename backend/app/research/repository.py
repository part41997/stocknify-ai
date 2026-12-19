"""Persist research jobs and orchestrated reports in PostgreSQL."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.research import ResearchJob, ResearchReport
from app.models.stock import Stock

UTC = timezone.utc


class ResearchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_stock(self, symbol: str, exchange: str, name: str | None = None, sector: str | None = None) -> Stock:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is None:
            stock = Stock(
                symbol=symbol.upper(),
                exchange=exchange.upper(),
                name=name or symbol.upper(),
                sector=sector,
            )
            self.session.add(stock)
            await self.session.flush()
            return stock
        if name and stock.name == stock.symbol:
            stock.name = name
        if sector and not stock.sector:
            stock.sector = sector
        return stock

    async def save_job(self, payload: dict) -> ResearchJob:
        job_id = UUID(str(payload["id"]))
        row = await self.session.get(ResearchJob, job_id)
        if row is None:
            row = ResearchJob(id=job_id, query=payload["query"], exchange=payload.get("exchange") or "NSE", steps={})
            self.session.add(row)
        row.query = payload["query"]
        row.symbol = payload.get("symbol")
        row.exchange = payload.get("exchange") or "NSE"
        row.status = payload["status"]
        row.current_step = payload.get("current_step")
        row.steps = payload.get("steps") or {}
        row.coverage = payload.get("coverage")
        row.warnings = payload.get("warnings")
        row.error_message = payload.get("error_message")
        row.started_at = _parse_dt(payload.get("started_at"))
        row.finished_at = _parse_dt(payload.get("finished_at"))
        if payload.get("stock_id"):
            row.stock_id = UUID(str(payload["stock_id"]))
        if payload.get("report_id"):
            row.report_id = UUID(str(payload["report_id"]))
        await self.session.flush()
        return row

    async def save_report(self, stock_id: UUID, report: dict, *, llm_model: str | None) -> ResearchReport:
        row = ResearchReport(
            stock_id=stock_id,
            title=f"{report.get('symbol')} research report",
            report_type="orchestrated",
            summary=report.get("summary"),
            content=report,
            llm_model=llm_model,
            generated_at=datetime.now(tz=UTC),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def latest_report(self, symbol: str, exchange: str) -> ResearchReport | None:
        result = await self.session.execute(
            select(ResearchReport)
            .join(Stock, Stock.id == ResearchReport.stock_id)
            .where(
                Stock.symbol == symbol.upper(),
                Stock.exchange == exchange.upper(),
                ResearchReport.report_type == "orchestrated",
            )
            .order_by(ResearchReport.generated_at.desc())
        )
        return result.scalars().first()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)
