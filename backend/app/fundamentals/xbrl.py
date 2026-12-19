"""Parse NSE/BSE Ind-AS and shareholding XBRL without inventing missing facts."""

from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

from app.fundamentals.numbers import parse_decimal
from app.fundamentals.periods import parse_date
from app.fundamentals.types import FinancialRecord, ShareholdingRecord

REVENUE_TAGS = ("RevenueFromOperations", "Revenue", "NetSalesOrRevenue")
OTHER_INCOME_TAGS = ("OtherIncome",)
PBT_TAGS = ("ProfitBeforeTax", "ProfitLossBeforeTax")
FINANCE_COST_TAGS = ("FinanceCosts", "InterestExpense")
NET_PROFIT_TAGS = ("ProfitLossForPeriod", "ProfitLossForThePeriod", "ProfitAfterTax")
EPS_TAGS = (
    "DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
    "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
    "DilutedEarningsPerShare",
    "BasicEarningsPerShare",
)
EBITDA_TAGS = ("EBITDA",)
OPERATING_TAGS = ("ProfitFromOperatingActivities", "OperatingProfit", "ProfitBeforeFinanceCostsAndTax")
DEPRECIATION_TAGS = ("DepreciationDepletionAndAmortisationExpense", "DepreciationAndAmortisation")
ASSET_TAGS = ("Assets", "TotalAssets")
LIABILITY_TAGS = ("Liabilities", "TotalLiabilities")
EQUITY_LIABILITY_TAGS = ("EquityAndLiabilities",)
DEBT_TAGS = (
    "Borrowings",
    "NoncurrentBorrowings",
    "CurrentBorrowings",
    "LongTermBorrowings",
    "ShortTermBorrowings",
    "DebtSecurities",
)
CASH_FLOW_TAGS = (
    "CashFlowsFromUsedInOperatingActivities",
    "CashFlowsFromUsedInOperations",
    "NetCashFromOperatingActivities",
)
EQUITY_TAGS = ("Equity", "EquityShareCapitalAndOtherEquity")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_root(payload: str | bytes) -> ET.Element:
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", errors="replace")
    return ET.fromstring(payload)


def _contexts(root: ET.Element) -> dict[str, dict[str, date | None]]:
    contexts: dict[str, dict[str, date | None]] = {}
    for element in root.iter():
        if _local(element.tag) != "context":
            continue
        context_id = element.attrib.get("id")
        if not context_id:
            continue
        start = end = instant = None
        for child in element.iter():
            name = _local(child.tag)
            if name == "startDate":
                start = parse_date(child.text)
            elif name == "endDate":
                end = parse_date(child.text)
            elif name == "instant":
                instant = parse_date(child.text)
        contexts[context_id] = {"start": start, "end": end or instant, "instant": instant}
    return contexts


def _facts(root: ET.Element) -> list[tuple[str, str | None, Decimal | None]]:
    facts: list[tuple[str, str | None, Decimal | None]] = []
    for element in root.iter():
        name = _local(element.tag)
        if name in {"xbrl", "schemaRef", "context", "unit", "period", "entity"}:
            continue
        if element.text is None:
            continue
        facts.append((name, element.attrib.get("contextRef"), parse_decimal(element.text)))
    return facts


def _duration_days(context: dict[str, date | None]) -> int | None:
    start = context.get("start")
    end = context.get("end")
    if start is None or end is None:
        return None
    return (end - start).days


def _pick_duration_fact(
    facts: list[tuple[str, str | None, Decimal | None]],
    tags: tuple[str, ...],
    contexts: dict[str, dict[str, date | None]],
    period_end: date | None,
    quarterly: bool,
) -> Decimal | None:
    candidates: list[tuple[int, Decimal]] = []
    for name, context_id, value in facts:
        if name not in tags or value is None or not context_id:
            continue
        context = contexts.get(context_id, {})
        end = context.get("end")
        if period_end and end and end != period_end:
            continue
        duration = _duration_days(context)
        score = 0
        if context_id in {"OneD", "One"}:
            score += 5
        if quarterly and duration is not None and 70 <= duration <= 110:
            score += 4
        if not quarterly and duration is not None and duration >= 300:
            score += 4
        if period_end and end == period_end:
            score += 2
        candidates.append((score, value))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _pick_instant_fact(
    facts: list[tuple[str, str | None, Decimal | None]],
    tags: tuple[str, ...],
    contexts: dict[str, dict[str, date | None]],
    period_end: date | None,
) -> Decimal | None:
    candidates: list[tuple[int, Decimal]] = []
    for name, context_id, value in facts:
        if name not in tags or value is None:
            continue
        context = contexts.get(context_id or "", {})
        instant = context.get("instant") or context.get("end")
        score = 1
        if period_end and instant == period_end:
            score += 3
        if context_id in {"OneI", "I", "AsOf"}:
            score += 2
        candidates.append((score, value))
    if not candidates:
        # Instant facts sometimes omit a matching context; take the first tagged value.
        for name, _context_id, value in facts:
            if name in tags and value is not None:
                return value
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _sum_debt(
    facts: list[tuple[str, str | None, Decimal | None]],
    contexts: dict[str, dict[str, date | None]],
    period_end: date | None,
) -> Decimal | None:
    total = _pick_instant_fact(facts, ("Borrowings",), contexts, period_end)
    if total is not None:
        return total
    parts = []
    for tag in ("NoncurrentBorrowings", "CurrentBorrowings", "LongTermBorrowings", "ShortTermBorrowings"):
        value = _pick_instant_fact(facts, (tag,), contexts, period_end)
        if value is not None:
            parts.append(value)
    if not parts:
        return None
    return sum(parts, Decimal("0"))


def parse_financial_xbrl(
    payload: str | bytes,
    *,
    symbol: str,
    exchange: str,
    statement_type: str,
    period_end: date,
    period_type: str,
    fiscal_year: int,
    fiscal_quarter: int | None,
    source: str,
    source_url: str | None,
    publication_date: date | None,
) -> FinancialRecord:
    root = _parse_root(payload)
    contexts = _contexts(root)
    facts = _facts(root)
    quarterly = period_type == "quarterly"

    revenue = _pick_duration_fact(facts, REVENUE_TAGS, contexts, period_end, quarterly)
    other_income = _pick_duration_fact(facts, OTHER_INCOME_TAGS, contexts, period_end, quarterly)
    pbt = _pick_duration_fact(facts, PBT_TAGS, contexts, period_end, quarterly)
    finance_costs = _pick_duration_fact(facts, FINANCE_COST_TAGS, contexts, period_end, quarterly)
    operating_income = _pick_duration_fact(facts, OPERATING_TAGS, contexts, period_end, quarterly)
    ebitda = _pick_duration_fact(facts, EBITDA_TAGS, contexts, period_end, quarterly)
    depreciation = _pick_duration_fact(facts, DEPRECIATION_TAGS, contexts, period_end, quarterly)
    net_profit = _pick_duration_fact(facts, NET_PROFIT_TAGS, contexts, period_end, quarterly)
    eps = _pick_duration_fact(facts, EPS_TAGS, contexts, period_end, quarterly)
    total_assets = _pick_instant_fact(facts, ASSET_TAGS, contexts, period_end)
    if total_assets is None:
        total_assets = _pick_instant_fact(facts, EQUITY_LIABILITY_TAGS, contexts, period_end)
    total_liabilities = _pick_instant_fact(facts, LIABILITY_TAGS, contexts, period_end)
    equity = _pick_instant_fact(facts, EQUITY_TAGS, contexts, period_end)
    if total_liabilities is None and total_assets is not None and equity is not None:
        total_liabilities = total_assets - equity
    debt = _sum_debt(facts, contexts, period_end)
    cash_flow = _pick_duration_fact(facts, CASH_FLOW_TAGS, contexts, period_end, quarterly)

    derived: list[str] = []
    if operating_income is None and pbt is not None and finance_costs is not None and other_income is not None:
        operating_income = pbt + finance_costs - other_income
        derived.append("operating_income")
    if ebitda is None and operating_income is not None and depreciation is not None:
        ebitda = operating_income + depreciation
        derived.append("ebitda")

    record = FinancialRecord(
        symbol=symbol.upper(),
        exchange=exchange.upper(),
        period_end=period_end,
        period_type=period_type,
        fiscal_year=fiscal_year,
        fiscal_quarter=fiscal_quarter,
        statement_type=statement_type,
        revenue=revenue,
        operating_income=operating_income,
        ebitda=ebitda,
        net_profit=net_profit,
        eps=eps,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        debt=debt,
        cash_flow=cash_flow,
        source=source,
        source_url=source_url,
        publication_date=publication_date,
        derived_fields=derived,
        raw_payload={"parser": "xbrl", "fact_count": len(facts)},
    )
    record.refresh_missing_fields()
    return record


def _as_holding_percent(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if abs(value) <= 1:
        return value * Decimal("100")
    return value


def _context_percent(
    facts: list[tuple[str, str | None, Decimal | None]],
    context_needles: tuple[str, ...],
) -> Decimal | None:
    for name, context_id, value in facts:
        if name != "ShareholdingAsAPercentageOfTotalNumberOfShares" or value is None or not context_id:
            continue
        if any(context_id.lower() == f"{needle.lower()}_contexti" for needle in context_needles):
            return _as_holding_percent(value)
    return None


def _percentage_fact(facts: list[tuple[str, str | None, Decimal | None]], needles: tuple[str, ...]) -> Decimal | None:
    for name, _context, value in facts:
        lowered = name.lower()
        if value is None:
            continue
        if any(needle in lowered for needle in needles) and "percent" in lowered:
            return _as_holding_percent(value)
    for name, _context, value in facts:
        lowered = name.lower()
        if value is None:
            continue
        if any(needle in lowered for needle in needles) and "shareholding" in lowered:
            return _as_holding_percent(value)
    return None


def parse_shareholding_xbrl(
    payload: str | bytes,
    *,
    symbol: str,
    exchange: str,
    as_of_date: date,
    source: str,
    source_url: str | None,
    publication_date: date | None,
) -> ShareholdingRecord:
    root = _parse_root(payload)
    facts = _facts(root)
    promoter = _context_percent(facts, ("ShareholdingOfPromoterAndPromoterGroup",)) or _percentage_fact(facts, ("promoter",))
    fii = _context_percent(facts, ("InstitutionsForeign",)) or _percentage_fact(
        facts, ("foreignportfolio", "fii", "institutionsforeign", "foreigninstitutional")
    )
    dii = _context_percent(facts, ("InstitutionsDomestic",)) or _percentage_fact(
        facts, ("domesticinstitutional", "dii")
    )
    public = _context_percent(facts, ("PublicShareholding",)) or _percentage_fact(facts, ("publicshareholding",))
    return ShareholdingRecord(
        symbol=symbol.upper(),
        exchange=exchange.upper(),
        as_of_date=as_of_date,
        promoter_holding=promoter,
        fii_holding=fii,
        dii_holding=dii,
        public_holding=public,
        source=source,
        source_url=source_url,
        publication_date=publication_date,
        raw_payload={"parser": "shp-xbrl", "fact_count": len(facts)},
    )
