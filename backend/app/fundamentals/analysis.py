"""Quarterly fundamental analysis. Missing values are reported, never filled."""

from decimal import Decimal
from typing import Any

from app.fundamentals.numbers import growth_pct, quantize_ratio
from app.fundamentals.types import REQUIRED_FIELDS, FinancialRecord, ShareholdingRecord

CHANGE_THRESHOLD = Decimal("2")


def _sorted_quarters(records: list[FinancialRecord], statement_type: str, limit: int) -> list[FinancialRecord]:
    quarterly = [
        record
        for record in records
        if record.statement_type == statement_type and record.period_type == "quarterly"
    ]
    quarterly.sort(key=lambda item: item.period_end)
    return quarterly[-limit:]


def _metric_series(records: list[FinancialRecord], field: str) -> list[dict[str, Any]]:
    series = []
    for index, record in enumerate(records):
        current = getattr(record, field)
        previous = getattr(records[index - 1], field) if index else None
        year_ago = None
        for candidate in records:
            if (
                candidate.fiscal_year == record.fiscal_year - 1
                and candidate.fiscal_quarter == record.fiscal_quarter
            ):
                year_ago = getattr(candidate, field)
                break
        qoq = growth_pct(current, previous)
        yoy = growth_pct(current, year_ago)
        series.append(
            {
                "period_end": record.period_end.isoformat(),
                "fiscal_year": record.fiscal_year,
                "fiscal_quarter": record.fiscal_quarter,
                "value": str(current) if current is not None else None,
                "qoq_growth_pct": str(quantize_ratio(qoq)) if qoq is not None else None,
                "yoy_growth_pct": str(quantize_ratio(yoy)) if yoy is not None else None,
                "qoq_change": _classify_change(qoq),
                "yoy_change": _classify_change(yoy),
                "source_url": record.source_url,
                "publication_date": record.publication_date.isoformat() if record.publication_date else None,
            }
        )
    return series


def _classify_change(growth: Decimal | None) -> str:
    if growth is None:
        return "unknown"
    if growth > CHANGE_THRESHOLD:
        return "positive"
    if growth < -CHANGE_THRESHOLD:
        return "negative"
    return "stable"


def _trend_label(series: list[dict[str, Any]]) -> str:
    values = [Decimal(item["value"]) for item in series if item["value"] is not None]
    if len(values) < 2:
        return "insufficient_data"
    ups = sum(1 for left, right in zip(values, values[1:]) if right > left)
    downs = sum(1 for left, right in zip(values, values[1:]) if right < left)
    if ups and not downs:
        return "improving"
    if downs and not ups:
        return "declining"
    if ups or downs:
        return "mixed"
    return "stable"


def _latest(records: list[FinancialRecord]) -> FinancialRecord | None:
    return records[-1] if records else None


def _debt_analysis(records: list[FinancialRecord]) -> dict[str, Any]:
    latest = _latest(records)
    series = _metric_series(records, "debt")
    debt_to_assets = None
    if latest and latest.debt is not None and latest.total_assets not in (None, Decimal("0")):
        debt_to_assets = latest.debt / latest.total_assets
    return {
        "latest_debt": str(latest.debt) if latest and latest.debt is not None else None,
        "debt_to_assets": str(quantize_ratio(debt_to_assets)) if debt_to_assets is not None else None,
        "trend": _trend_label(series),
        "series": series,
        "notes": _debt_notes(latest, debt_to_assets),
    }


def _debt_notes(latest: FinancialRecord | None, debt_to_assets: Decimal | None) -> list[str]:
    notes: list[str] = []
    if latest is None or latest.debt is None:
        notes.append("Debt figures are missing for the latest quarter.")
        return notes
    if debt_to_assets is None:
        notes.append("Debt is available, but total assets are missing so leverage ratios were not calculated.")
    elif debt_to_assets > Decimal("0.5"):
        notes.append("Debt is more than half of reported total assets.")
    elif debt_to_assets < Decimal("0.2"):
        notes.append("Reported leverage is modest relative to total assets.")
    if latest.cash_flow is not None and latest.cash_flow < 0:
        notes.append("Operating cash flow is negative in the latest available period.")
    return notes


def _score_statement(records: list[FinancialRecord], holdings: list[ShareholdingRecord]) -> dict[str, Any]:
    latest = _latest(records)
    components: dict[str, Decimal] = {}
    missing: list[str] = []

    if latest is None:
        return {
            "score": None,
            "coverage": 0,
            "components": {},
            "missing_fields": list(REQUIRED_FIELDS),
            "reason": "insufficient_data",
        }

    revenue_series = _metric_series(records, "revenue")
    profit_series = _metric_series(records, "net_profit")
    latest_revenue = revenue_series[-1] if revenue_series else None
    latest_profit = profit_series[-1] if profit_series else None

    if latest_revenue and latest_revenue["yoy_growth_pct"] is not None:
        components["revenue_growth"] = _growth_score(Decimal(latest_revenue["yoy_growth_pct"]))
    else:
        missing.append("revenue_yoy")
    if latest_profit and latest_profit["yoy_growth_pct"] is not None:
        components["profit_growth"] = _growth_score(Decimal(latest_profit["yoy_growth_pct"]))
    else:
        missing.append("profit_yoy")
    if latest.operating_margin is not None:
        components["operating_margin"] = _margin_score(latest.operating_margin)
    else:
        missing.append("operating_margin")
    if latest.net_profit_margin is not None:
        components["net_profit_margin"] = _margin_score(latest.net_profit_margin)
    else:
        missing.append("net_profit_margin")
    roe = latest.roe if latest.roe is not None else _ttm_return(records, "net_profit")
    roce = latest.roce if latest.roce is not None else _ttm_return(records, "operating_income")
    if roe is not None:
        components["roe"] = _return_score(roe)
    else:
        missing.append("roe")
    if roce is not None:
        components["roce"] = _return_score(roce)
    else:
        missing.append("roce")
    if latest.debt is not None and latest.total_assets not in (None, Decimal("0")):
        components["leverage"] = _leverage_score(latest.debt / latest.total_assets)
    else:
        missing.append("debt")
    if latest.cash_flow is not None:
        components["cash_flow"] = Decimal("80") if latest.cash_flow > 0 else Decimal("30")
    else:
        missing.append("cash_flow")

    latest_holding = holdings[-1] if holdings else None
    promoter = latest.promoter_holding
    if promoter is None and latest_holding is not None:
        promoter = latest_holding.promoter_holding
    if promoter is not None:
        components["promoter_holding"] = _promoter_score(promoter)
    else:
        missing.append("promoter_holding")

    if not components:
        score = None
    else:
        score = sum(components.values(), Decimal("0")) / Decimal(len(components))
        score = max(Decimal("0"), min(Decimal("100"), score)).quantize(Decimal("0.01"))

    coverage = int((len(components) / 9) * 100)
    return {
        "score": str(score) if score is not None else None,
        "coverage": coverage,
        "components": {key: str(value.quantize(Decimal("0.01"))) for key, value in components.items()},
        "missing_fields": missing + [field for field in latest.missing_fields if field not in missing],
        "reason": None if score is not None else "insufficient_data",
    }


def _ttm_return(records: list[FinancialRecord], field: str) -> Decimal | None:
    if len(records) < 4:
        return None
    window = records[-4:]
    values = [getattr(record, field) for record in window]
    latest = window[-1]
    if any(value is None for value in values):
        return None
    equity = None
    if latest.total_assets is not None and latest.total_liabilities is not None:
        equity = latest.total_assets - latest.total_liabilities
    denominator = equity
    if field == "operating_income":
        if equity is not None and latest.debt is not None:
            denominator = equity + latest.debt
        elif latest.total_assets is not None:
            denominator = latest.total_assets
    ratio = None if denominator in (None, Decimal("0")) else (sum(values, Decimal("0")) / denominator) * Decimal("100")
    return ratio


def _growth_score(growth: Decimal) -> Decimal:
    if growth >= 20:
        return Decimal("90")
    if growth >= 10:
        return Decimal("75")
    if growth >= 0:
        return Decimal("60")
    if growth >= -10:
        return Decimal("40")
    return Decimal("20")


def _margin_score(margin: Decimal) -> Decimal:
    if margin >= 20:
        return Decimal("85")
    if margin >= 10:
        return Decimal("70")
    if margin >= 0:
        return Decimal("50")
    return Decimal("20")


def _return_score(value: Decimal) -> Decimal:
    if value >= 18:
        return Decimal("90")
    if value >= 12:
        return Decimal("75")
    if value >= 8:
        return Decimal("60")
    if value >= 0:
        return Decimal("40")
    return Decimal("20")


def _leverage_score(ratio: Decimal) -> Decimal:
    if ratio <= Decimal("0.2"):
        return Decimal("85")
    if ratio <= Decimal("0.4"):
        return Decimal("65")
    if ratio <= Decimal("0.6"):
        return Decimal("45")
    return Decimal("25")


def _promoter_score(value: Decimal) -> Decimal:
    if value >= 50:
        return Decimal("80")
    if value >= 30:
        return Decimal("65")
    return Decimal("45")


def _strengths_weaknesses(
    records: list[FinancialRecord],
    holdings: list[ShareholdingRecord],
) -> tuple[list[str], list[str], list[str]]:
    latest = _latest(records)
    strengths: list[str] = []
    weaknesses: list[str] = []
    risks: list[str] = []
    if latest is None:
        risks.append("No quarterly financial records are available.")
        return strengths, weaknesses, risks

    revenue = _metric_series(records, "revenue")
    profit = _metric_series(records, "net_profit")
    if revenue and revenue[-1]["yoy_change"] == "positive":
        strengths.append("Revenue grew year on year in the latest quarter.")
    if revenue and revenue[-1]["yoy_change"] == "negative":
        weaknesses.append("Revenue declined year on year in the latest quarter.")
    if profit and profit[-1]["yoy_change"] == "positive":
        strengths.append("Net profit grew year on year in the latest quarter.")
    if profit and profit[-1]["yoy_change"] == "negative":
        weaknesses.append("Net profit declined year on year in the latest quarter.")
    if latest.operating_margin is not None and latest.operating_margin >= 15:
        strengths.append("Operating margin is healthy in the latest reported quarter.")
    if latest.operating_margin is not None and latest.operating_margin < 8:
        weaknesses.append("Operating margin is thin in the latest reported quarter.")
    if latest.net_profit is not None and latest.net_profit < 0:
        weaknesses.append("The latest quarter reported a net loss.")
        risks.append("Continued losses would pressure equity value and funding capacity.")
    if latest.cash_flow is not None and latest.cash_flow < 0:
        risks.append("Negative operating cash flow increases funding risk.")
    if latest.debt is not None and latest.total_assets not in (None, 0) and latest.debt / latest.total_assets > Decimal("0.5"):
        risks.append("High debt relative to assets increases refinancing and interest-rate risk.")
    if latest.missing_fields:
        risks.append("Some required financial fields are missing and were left blank.")
    if len(records) < 4:
        risks.append("Fewer than four comparable quarters are available.")

    latest_holding = holdings[-1] if holdings else None
    previous_holding = holdings[-2] if len(holdings) > 1 else None
    if latest_holding and latest_holding.promoter_holding is not None and latest_holding.promoter_holding < 30:
        risks.append("Promoter holding is below 30%.")
    if (
        latest_holding
        and previous_holding
        and latest_holding.fii_holding is not None
        and previous_holding.fii_holding is not None
        and latest_holding.fii_holding < previous_holding.fii_holding
    ):
        risks.append("FII holding declined versus the previous reported period.")
    return strengths, weaknesses, risks


def analyze_statement(
    records: list[FinancialRecord],
    holdings: list[ShareholdingRecord],
    *,
    statement_type: str,
    quarters: int = 8,
) -> dict[str, Any]:
    window = max(4, min(quarters, 8))
    selected = _sorted_quarters(records, statement_type, window)
    score = _score_statement(selected, holdings)
    strengths, weaknesses, risks = _strengths_weaknesses(selected, holdings)
    return {
        "statement_type": statement_type,
        "quarters_compared": len(selected),
        "revenue_trend": {"label": _trend_label(_metric_series(selected, "revenue")), "series": _metric_series(selected, "revenue")},
        "profit_trend": {"label": _trend_label(_metric_series(selected, "net_profit")), "series": _metric_series(selected, "net_profit")},
        "margin_trend": {
            "operating": {"label": _trend_label(_metric_series(selected, "operating_margin")), "series": _metric_series(selected, "operating_margin")},
            "net_profit": {"label": _trend_label(_metric_series(selected, "net_profit_margin")), "series": _metric_series(selected, "net_profit_margin")},
        },
        "debt_analysis": _debt_analysis(selected),
        "financial_strengths": strengths,
        "financial_weaknesses": weaknesses,
        "important_risks": risks,
        "fundamental_score": score["score"],
        "score_detail": score,
        "records": [_record_payload(record) for record in selected],
    }


def analyze_financials(
    symbol: str,
    records: list[FinancialRecord],
    holdings: list[ShareholdingRecord] | None = None,
    *,
    exchange: str = "NSE",
    quarters: int = 8,
) -> dict[str, Any]:
    holdings = holdings or []
    standalone = analyze_statement(records, holdings, statement_type="standalone", quarters=quarters)
    consolidated = analyze_statement(records, holdings, statement_type="consolidated", quarters=quarters)
    preferred = consolidated if consolidated["quarters_compared"] else standalone
    preferred_quarters = _sorted_quarters(records, preferred["statement_type"], 8)
    roe_ttm = _ttm_return(preferred_quarters, "net_profit")
    roce_ttm = _ttm_return(preferred_quarters, "operating_income")
    missing = sorted({field for record in records for field in record.missing_fields})
    latest_holding = holdings[-1] if holdings else None
    if latest_holding is not None:
        for field_name, value in (
            ("promoter_holding", latest_holding.promoter_holding),
            ("fii_holding", latest_holding.fii_holding),
            ("dii_holding", latest_holding.dii_holding),
        ):
            if value is not None and field_name in missing:
                missing.remove(field_name)
    annual = [
        _record_payload(record)
        for record in sorted(records, key=lambda item: item.period_end)
        if record.period_type == "annual"
    ]
    return {
        "symbol": symbol.upper(),
        "exchange": exchange.upper(),
        "revenue_trend": preferred["revenue_trend"],
        "profit_trend": preferred["profit_trend"],
        "margin_trend": preferred["margin_trend"],
        "debt_analysis": preferred["debt_analysis"],
        "financial_strengths": preferred["financial_strengths"],
        "financial_weaknesses": preferred["financial_weaknesses"],
        "important_risks": preferred["important_risks"],
        "fundamental_score": preferred["fundamental_score"],
        "returns": {
            "roe_ttm": str(quantize_ratio(roe_ttm)) if roe_ttm is not None else None,
            "roce_ttm": str(quantize_ratio(roce_ttm)) if roce_ttm is not None else None,
        },
        "statement_type_used": preferred["statement_type"] if preferred["quarters_compared"] else None,
        "standalone": standalone,
        "consolidated": consolidated,
        "annual_records": annual,
        "shareholding": [
            {
                "as_of_date": row.as_of_date.isoformat(),
                "promoter_holding": str(row.promoter_holding) if row.promoter_holding is not None else None,
                "fii_holding": str(row.fii_holding) if row.fii_holding is not None else None,
                "dii_holding": str(row.dii_holding) if row.dii_holding is not None else None,
                "source_url": row.source_url,
                "publication_date": row.publication_date.isoformat() if row.publication_date else None,
            }
            for row in holdings
        ],
        "missing_fields": missing,
        "notes": [
            "Missing financial values are left blank and are never estimated.",
            "Standalone and consolidated figures are analysed separately.",
        ],
    }


def _record_payload(record: FinancialRecord) -> dict[str, Any]:
    payload = {
        "period_end": record.period_end.isoformat(),
        "period_type": record.period_type,
        "fiscal_year": record.fiscal_year,
        "fiscal_quarter": record.fiscal_quarter,
        "statement_type": record.statement_type,
        "source": record.source,
        "source_url": record.source_url,
        "publication_date": record.publication_date.isoformat() if record.publication_date else None,
        "derived_fields": record.derived_fields,
        "missing_fields": record.missing_fields,
    }
    for field in REQUIRED_FIELDS:
        value = getattr(record, field)
        payload[field] = str(value) if value is not None else None
    return payload
