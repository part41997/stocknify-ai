"""Fill derived ratios only when every required input is present."""

from decimal import Decimal

from app.fundamentals.numbers import margin_pct, safe_div
from app.fundamentals.types import FinancialRecord


def apply_derived_metrics(record: FinancialRecord) -> FinancialRecord:
    if record.operating_margin is None:
        derived = margin_pct(record.operating_income, record.revenue)
        if derived is not None:
            record.operating_margin = derived
            record.derived_fields.append("operating_margin")

    if record.net_profit_margin is None:
        derived = margin_pct(record.net_profit, record.revenue)
        if derived is not None:
            record.net_profit_margin = derived
            record.derived_fields.append("net_profit_margin")

    equity = None
    if record.total_assets is not None and record.total_liabilities is not None:
        equity = record.total_assets - record.total_liabilities

    # Quarterly profit is not annualised here. ROE/ROCE are derived only for annual periods
    # unless the source already reported them.
    if record.period_type == "annual" and record.roe is None:
        derived_roe = safe_div(record.net_profit, equity)
        if derived_roe is not None:
            record.roe = derived_roe * Decimal("100")
            record.derived_fields.append("roe")

    capital_employed = None
    if equity is not None and record.debt is not None:
        capital_employed = equity + record.debt
    elif record.total_assets is not None and record.total_liabilities is not None:
        capital_employed = record.total_assets

    if record.period_type == "annual" and record.roce is None:
        derived_roce = safe_div(record.operating_income, capital_employed)
        if derived_roce is not None:
            record.roce = derived_roce * Decimal("100")
            record.derived_fields.append("roce")

    record.refresh_missing_fields()
    return record


def merge_records(existing: FinancialRecord, incoming: FinancialRecord) -> FinancialRecord:
    """Keep previously stored values when the new payload leaves a field empty."""

    merged = incoming
    for field_name in (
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
        "source_url",
        "publication_date",
        "filed_at",
    ):
        if getattr(merged, field_name) is None and getattr(existing, field_name) is not None:
            setattr(merged, field_name, getattr(existing, field_name))
    return apply_derived_metrics(merged)
