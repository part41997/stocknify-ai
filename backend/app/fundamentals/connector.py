"""Combine NSE and BSE public filing retrieval."""

from app.core.config import Settings, get_settings
from app.fundamentals.bse import BseFilingClient
from app.fundamentals.http import FilingHttpClient, HttpxFilingClient
from app.fundamentals.nse import NseFilingClient
from app.fundamentals.types import FilingFetchResult, FinancialRecord, ShareholdingRecord


class FilingConnector:
    def __init__(
        self,
        http: FilingHttpClient | None = None,
        settings: Settings | None = None,
        nse: NseFilingClient | None = None,
        bse: BseFilingClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.http = http or HttpxFilingClient(self.settings)
        self.nse = nse or NseFilingClient(self.http, self.settings)
        self.bse = bse or BseFilingClient(self.http, self.settings)

    def fetch(self, symbol: str, exchange: str = "NSE") -> FilingFetchResult:
        exchange = exchange.upper()
        primary = self.nse.fetch(symbol, "NSE") if exchange == "NSE" else self.bse.fetch(symbol, "BSE")
        secondary = None
        if primary.upload_required:
            secondary = self.bse.fetch(symbol, "BSE") if exchange == "NSE" else self.nse.fetch(symbol, "NSE")

        records = list(primary.records)
        holdings = list(primary.shareholding)
        sources = list(primary.sources)
        errors = list(primary.errors)
        if secondary is not None:
            records.extend(secondary.records)
            holdings.extend(secondary.shareholding)
            sources.extend(secondary.sources)
            errors.extend(secondary.errors)

        records = _dedupe_records(records)
        holdings = _dedupe_holdings(holdings)
        usable = [record for record in records if record.revenue is not None or record.net_profit is not None]
        return FilingFetchResult(
            records=records,
            shareholding=holdings,
            sources=sources,
            errors=errors,
            upload_required=not usable,
        )


def _dedupe_records(records: list[FinancialRecord]) -> list[FinancialRecord]:
    chosen: dict[tuple, FinancialRecord] = {}
    for record in records:
        key = (record.period_end, record.period_type, record.statement_type)
        current = chosen.get(key)
        if current is None or _richness(record) > _richness(current):
            chosen[key] = record
    return sorted(chosen.values(), key=lambda item: item.period_end)


def _dedupe_holdings(rows: list[ShareholdingRecord]) -> list[ShareholdingRecord]:
    chosen: dict = {}
    for row in rows:
        current = chosen.get(row.as_of_date)
        if current is None or _holding_richness(row) > _holding_richness(current):
            chosen[row.as_of_date] = row
    return sorted(chosen.values(), key=lambda item: item.as_of_date)


def _richness(record: FinancialRecord) -> int:
    fields = (
        record.revenue,
        record.operating_income,
        record.ebitda,
        record.net_profit,
        record.eps,
        record.total_assets,
        record.debt,
        record.cash_flow,
    )
    return sum(value is not None for value in fields)


def _holding_richness(row: ShareholdingRecord) -> int:
    return sum(value is not None for value in (row.promoter_holding, row.fii_holding, row.dii_holding))
