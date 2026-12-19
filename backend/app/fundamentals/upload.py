"""Manual CSV/XLSX financial uploads used when exchange retrieval fails."""

from io import BytesIO
from typing import Any

import pandas as pd

from app.fundamentals.normalize import apply_derived_metrics
from app.fundamentals.numbers import as_percent, parse_decimal
from app.fundamentals.periods import detect_period, parse_date
from app.fundamentals.types import FinancialRecord, ShareholdingRecord

COLUMN_ALIASES = {
    "symbol": {"symbol", "ticker", "nse_symbol", "scrip"},
    "exchange": {"exchange"},
    "period_end": {"period_end", "period", "quarter_end", "to_date", "as_of_date"},
    "period_type": {"period_type", "periodtype", "result_type"},
    "statement_type": {"statement_type", "statement", "consolidated", "standalone"},
    "revenue": {"revenue", "sales", "revenue_from_operations", "total_income"},
    "operating_income": {"operating_income", "operating_profit", "ebit", "operatingincome"},
    "ebitda": {"ebitda"},
    "net_profit": {"net_profit", "net_income", "pat", "profit_after_tax"},
    "eps": {"eps", "diluted_eps", "basic_eps"},
    "total_assets": {"total_assets", "assets"},
    "total_liabilities": {"total_liabilities", "liabilities"},
    "debt": {"debt", "total_debt", "borrowings"},
    "cash_flow": {"cash_flow", "operating_cash_flow", "cfo"},
    "operating_margin": {"operating_margin", "opm"},
    "net_profit_margin": {"net_profit_margin", "npm", "pat_margin"},
    "roe": {"roe"},
    "roce": {"roce"},
    "promoter_holding": {"promoter_holding", "promoter_pct", "promoter"},
    "fii_holding": {"fii_holding", "fii_pct", "fii"},
    "dii_holding": {"dii_holding", "dii_pct", "dii"},
    "source_url": {"source_url", "url", "filing_url"},
    "publication_date": {"publication_date", "filed_at", "filing_date", "published_at"},
    "unit": {"unit", "units"},
}


class UploadParseError(ValueError):
    """Raised when an uploaded financial file cannot be parsed."""


def _normalize_header(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def _map_columns(columns: list[str]) -> dict[str, str]:
    normalized = {_normalize_header(column): column for column in columns}
    mapping: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[canonical] = normalized[alias]
                break
    return mapping


def _read_frame(filename: str, content: bytes) -> pd.DataFrame:
    lower = filename.lower()
    buffer = BytesIO(content)
    try:
        if lower.endswith(".csv"):
            return pd.read_csv(buffer)
        if lower.endswith(".xlsx") or lower.endswith(".xls"):
            return pd.read_excel(buffer)
    except Exception as exc:  # noqa: BLE001
        raise UploadParseError(f"Unable to read {filename}: {exc}") from exc
    raise UploadParseError("Upload a CSV or XLSX file.")


def _statement_type(value: Any) -> str:
    text = str(value or "consolidated").strip().lower()
    if text in {"standalone", "non-consolidated", "nonconsolidated", "false", "0"}:
        return "standalone"
    return "consolidated"


def _scale(value, unit: str | None):
    if value is None:
        return None
    unit_text = (unit or "").strip().lower()
    if unit_text in {"crore", "cr", "inr_crore", "inr crore"}:
        return value * 10_000_000
    if unit_text in {"lakh", "lac", "inr_lakh"}:
        return value * 100_000
    return value


def parse_financial_upload(
    filename: str,
    content: bytes,
    *,
    default_symbol: str,
    default_exchange: str = "NSE",
) -> tuple[list[FinancialRecord], list[ShareholdingRecord]]:
    frame = _read_frame(filename, content)
    if frame.empty:
        raise UploadParseError("The uploaded file has no rows.")
    mapping = _map_columns([str(column) for column in frame.columns])
    if "period_end" not in mapping:
        raise UploadParseError("The file must include a period_end column.")

    records: list[FinancialRecord] = []
    holdings: list[ShareholdingRecord] = []
    for row in frame.to_dict(orient="records"):
        period_end = parse_date(row.get(mapping["period_end"]))
        if period_end is None:
            continue
        hint = str(row.get(mapping["period_type"])) if "period_type" in mapping else None
        period_type, fiscal_year, fiscal_quarter = detect_period(period_end, period_hint=hint)
        symbol = str(row.get(mapping["symbol"]) if "symbol" in mapping else default_symbol).strip().upper()
        exchange = str(row.get(mapping["exchange"]) if "exchange" in mapping else default_exchange).strip().upper()
        statement = _statement_type(row.get(mapping["statement_type"]) if "statement_type" in mapping else None)
        unit = str(row.get(mapping["unit"])) if "unit" in mapping else None
        publication = parse_date(row.get(mapping["publication_date"])) if "publication_date" in mapping else None
        raw_url = row.get(mapping["source_url"]) if "source_url" in mapping else None
        source_url = str(raw_url).strip() if raw_url not in (None, "") and str(raw_url).lower() != "nan" else None

        def money(field: str):
            if field not in mapping:
                return None
            return _scale(parse_decimal(row.get(mapping[field])), unit)

        def ratio(field: str):
            if field not in mapping:
                return None
            return as_percent(parse_decimal(row.get(mapping[field])))

        record = FinancialRecord(
            symbol=symbol or default_symbol.upper(),
            exchange=exchange or default_exchange.upper(),
            period_end=period_end,
            period_type=period_type,
            fiscal_year=fiscal_year,
            fiscal_quarter=fiscal_quarter,
            statement_type=statement,
            revenue=money("revenue"),
            operating_income=money("operating_income"),
            ebitda=money("ebitda"),
            net_profit=money("net_profit"),
            eps=parse_decimal(row.get(mapping["eps"])) if "eps" in mapping else None,
            total_assets=money("total_assets"),
            total_liabilities=money("total_liabilities"),
            debt=money("debt"),
            cash_flow=money("cash_flow"),
            operating_margin=ratio("operating_margin"),
            net_profit_margin=ratio("net_profit_margin"),
            roe=ratio("roe"),
            roce=ratio("roce"),
            promoter_holding=ratio("promoter_holding"),
            fii_holding=ratio("fii_holding"),
            dii_holding=ratio("dii_holding"),
            source="manual_upload",
            source_url=source_url,
            publication_date=publication,
            raw_payload={"filename": filename},
        )
        records.append(apply_derived_metrics(record))

        if any(record_field is not None for record_field in (record.promoter_holding, record.fii_holding, record.dii_holding)):
            holdings.append(
                ShareholdingRecord(
                    symbol=record.symbol,
                    exchange=record.exchange,
                    as_of_date=period_end,
                    promoter_holding=record.promoter_holding,
                    fii_holding=record.fii_holding,
                    dii_holding=record.dii_holding,
                    source="manual_upload",
                    source_url=source_url,
                    publication_date=publication,
                )
            )
    if not records:
        raise UploadParseError("No usable financial rows were found.")
    return records, holdings
