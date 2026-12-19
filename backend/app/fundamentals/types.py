"""Normalized fundamental records. Missing values stay None."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any


REQUIRED_FIELDS = (
    "revenue",
    "operating_income",
    "ebitda",
    "net_profit",
    "eps",
    "total_assets",
    "total_liabilities",
    "debt",
    "cash_flow",
    "operating_margin",
    "net_profit_margin",
    "roe",
    "roce",
    "promoter_holding",
    "fii_holding",
    "dii_holding",
)


@dataclass
class FinancialRecord:
    symbol: str
    exchange: str
    period_end: date
    period_type: str
    fiscal_year: int
    fiscal_quarter: int | None
    statement_type: str
    revenue: Decimal | None = None
    operating_income: Decimal | None = None
    ebitda: Decimal | None = None
    net_profit: Decimal | None = None
    eps: Decimal | None = None
    total_assets: Decimal | None = None
    total_liabilities: Decimal | None = None
    debt: Decimal | None = None
    cash_flow: Decimal | None = None
    operating_margin: Decimal | None = None
    net_profit_margin: Decimal | None = None
    roe: Decimal | None = None
    roce: Decimal | None = None
    promoter_holding: Decimal | None = None
    fii_holding: Decimal | None = None
    dii_holding: Decimal | None = None
    source: str | None = None
    source_url: str | None = None
    publication_date: date | None = None
    filed_at: datetime | None = None
    derived_fields: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    raw_payload: dict[str, Any] = field(default_factory=dict)

    def refresh_missing_fields(self) -> None:
        self.missing_fields = [name for name in REQUIRED_FIELDS if getattr(self, name) is None]


@dataclass
class ShareholdingRecord:
    symbol: str
    exchange: str
    as_of_date: date
    promoter_holding: Decimal | None = None
    fii_holding: Decimal | None = None
    dii_holding: Decimal | None = None
    public_holding: Decimal | None = None
    source: str | None = None
    source_url: str | None = None
    publication_date: date | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class FilingFetchResult:
    records: list[FinancialRecord]
    shareholding: list[ShareholdingRecord]
    sources: list[dict[str, Any]]
    errors: list[str]
    upload_required: bool = False
