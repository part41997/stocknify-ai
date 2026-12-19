"""Tests for fundamental calculations, missing data, parsing, and filings."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import pandas as pd
import pytest

from app.fundamentals.analysis import analyze_financials
from app.fundamentals.bse import _period_end_from_subject
from app.fundamentals.connector import FilingConnector
from app.fundamentals.normalize import apply_derived_metrics
from app.fundamentals.numbers import growth_pct, margin_pct, parse_decimal
from app.fundamentals.periods import detect_period, fiscal_year_for
from app.fundamentals.types import FinancialRecord, ShareholdingRecord
from app.fundamentals.upload import parse_financial_upload
from app.fundamentals.xbrl import parse_financial_xbrl, parse_shareholding_xbrl


def _record(**overrides) -> FinancialRecord:
    payload = dict(
        symbol="TCS",
        exchange="NSE",
        period_end=date(2026, 9, 30),
        period_type="quarterly",
        fiscal_year=2027,
        fiscal_quarter=2,
        statement_type="consolidated",
        revenue=Decimal("100"),
        operating_income=Decimal("20"),
        ebitda=Decimal("25"),
        net_profit=Decimal("15"),
        eps=Decimal("10"),
        total_assets=Decimal("200"),
        total_liabilities=Decimal("80"),
        debt=Decimal("30"),
        cash_flow=Decimal("12"),
    )
    payload.update(overrides)
    record = FinancialRecord(**payload)
    return apply_derived_metrics(record)


def test_parse_decimal_treats_blank_and_na_as_missing() -> None:
    assert parse_decimal("") is None
    assert parse_decimal("NA") is None
    assert parse_decimal("-") is None
    assert parse_decimal("1,234.50") == Decimal("1234.50")


def test_growth_and_margin_do_not_invent_missing_values() -> None:
    assert growth_pct(Decimal("110"), Decimal("100")) == Decimal("10")
    assert growth_pct(None, Decimal("100")) is None
    assert growth_pct(Decimal("110"), None) is None
    assert growth_pct(Decimal("110"), Decimal("0")) is None
    assert margin_pct(Decimal("20"), Decimal("100")) == Decimal("20")
    assert margin_pct(Decimal("20"), None) is None
    assert margin_pct(None, Decimal("100")) is None


def test_derived_metrics_require_all_inputs() -> None:
    complete = _record()
    assert complete.operating_margin == Decimal("20")
    assert complete.net_profit_margin == Decimal("15")
    assert complete.roe is None
    annual = _record(period_type="annual", fiscal_quarter=None, period_end=date(2026, 3, 31), fiscal_year=2026)
    assert annual.roe == Decimal("12.5")
    incomplete = _record(revenue=None, total_liabilities=None, operating_margin=None, net_profit_margin=None, roe=None, roce=None)
    assert incomplete.operating_margin is None
    assert incomplete.net_profit_margin is None
    assert incomplete.roe is None
    assert "revenue" in incomplete.missing_fields
    assert "roe" in incomplete.missing_fields


def test_detect_quarterly_and_annual_periods() -> None:
    period_type, fiscal_year, quarter = detect_period(date(2026, 9, 30), period_hint="Quarterly")
    assert period_type == "quarterly"
    assert fiscal_year == 2027
    assert quarter == 2
    annual_type, annual_year, annual_quarter = detect_period(
        date(2026, 3, 31),
        period_hint="Annual",
        start=date(2025, 4, 1),
    )
    assert annual_type == "annual"
    assert annual_year == 2026
    assert annual_quarter is None
    assert fiscal_year_for(date(2026, 3, 31)) == 2026


def test_analysis_compares_qoq_yoy_and_keeps_statement_types_separate() -> None:
    records = [
        _record(period_end=date(2025, 9, 30), fiscal_year=2026, fiscal_quarter=2, revenue=Decimal("80"), net_profit=Decimal("10")),
        _record(period_end=date(2026, 6, 30), fiscal_year=2027, fiscal_quarter=1, revenue=Decimal("90"), net_profit=Decimal("12")),
        _record(period_end=date(2026, 9, 30), fiscal_year=2027, fiscal_quarter=2, revenue=Decimal("100"), net_profit=Decimal("15")),
        _record(
            period_end=date(2026, 9, 30),
            statement_type="standalone",
            revenue=Decimal("70"),
            net_profit=Decimal("9"),
        ),
    ]
    analysis = analyze_financials("TCS", records, quarters=8)
    consolidated = analysis["consolidated"]
    standalone = analysis["standalone"]
    latest = consolidated["revenue_trend"]["series"][-1]
    assert latest["qoq_growth_pct"] == "11.1111"
    assert latest["yoy_growth_pct"] == "25.0000"
    assert latest["yoy_change"] == "positive"
    assert standalone["records"][0]["revenue"] == "70"
    assert analysis["fundamental_score"] is not None
    assert 0 <= float(analysis["fundamental_score"]) <= 100
    assert "revenue_trend" in analysis
    assert "profit_trend" in analysis
    assert "margin_trend" in analysis
    assert "debt_analysis" in analysis


def test_analysis_missing_history_does_not_invent_growth_or_score_inputs() -> None:
    records = [
        _record(
            revenue=None,
            operating_income=None,
            ebitda=None,
            net_profit=None,
            eps=None,
            total_assets=None,
            total_liabilities=None,
            debt=None,
            cash_flow=None,
            operating_margin=None,
            net_profit_margin=None,
            roe=None,
            roce=None,
        )
    ]
    analysis = analyze_financials("INFY", records)
    latest = analysis["consolidated"]["revenue_trend"]["series"][-1]
    assert latest["value"] is None
    assert latest["qoq_growth_pct"] is None
    assert latest["yoy_growth_pct"] is None
    assert latest["yoy_change"] == "unknown"
    assert analysis["fundamental_score"] is None
    assert "revenue" in analysis["missing_fields"]
    assert analysis["debt_analysis"]["latest_debt"] is None


def test_csv_upload_leaves_blank_fields_empty() -> None:
    csv = (
        "period_end,statement_type,revenue,operating_income,net_profit,debt,source_url,publication_date\n"
        "2026-09-30,consolidated,100,20,15,,https://www.nseindia.com/example,2026-10-18\n"
        "2026-06-30,consolidated,90,,12,25,https://www.nseindia.com/example,2026-07-15\n"
    )
    records, _holdings = parse_financial_upload("results.csv", csv.encode(), default_symbol="TCS")
    latest = [record for record in records if record.period_end == date(2026, 9, 30)][0]
    previous = [record for record in records if record.period_end == date(2026, 6, 30)][0]
    assert latest.debt is None
    assert latest.source_url == "https://www.nseindia.com/example"
    assert latest.publication_date == date(2026, 10, 18)
    assert previous.operating_income is None
    assert previous.operating_margin is None
    assert latest.operating_margin == Decimal("20")


def test_xlsx_upload_parses_available_columns() -> None:
    frame = pd.DataFrame(
        [
            {
                "period_end": "2026-03-31",
                "period_type": "annual",
                "statement_type": "standalone",
                "revenue": 400,
                "net_profit": 40,
                "promoter_holding": 51.2,
            }
        ]
    )
    buffer = BytesIO()
    frame.to_excel(buffer, index=False)
    records, holdings = parse_financial_upload("results.xlsx", buffer.getvalue(), default_symbol="INFY")
    assert records[0].period_type == "annual"
    assert records[0].statement_type == "standalone"
    assert records[0].ebitda is None
    assert holdings[0].promoter_holding == Decimal("51.2")


def test_xbrl_parser_extracts_reported_facts_only() -> None:
    xml = """
    <xbrl>
      <context id="OneD">
        <period><startDate>2026-07-01</startDate><endDate>2026-09-30</endDate></period>
      </context>
      <context id="OneI">
        <period><instant>2026-09-30</instant></period>
      </context>
      <RevenueFromOperations contextRef="OneD">1000</RevenueFromOperations>
      <ProfitLossForPeriod contextRef="OneD">120</ProfitLossForPeriod>
      <DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations contextRef="OneD">4.5</DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations>
      <Assets contextRef="OneI">5000</Assets>
      <Borrowings contextRef="OneI">800</Borrowings>
    </xbrl>
    """
    record = parse_financial_xbrl(
        xml,
        symbol="RELIANCE",
        exchange="NSE",
        statement_type="consolidated",
        period_end=date(2026, 9, 30),
        period_type="quarterly",
        fiscal_year=2027,
        fiscal_quarter=2,
        source="nse",
        source_url="https://nsearchives.nseindia.com/example.xml",
        publication_date=date(2026, 10, 18),
    )
    record = apply_derived_metrics(record)
    assert record.revenue == Decimal("1000")
    assert record.net_profit == Decimal("120")
    assert record.eps == Decimal("4.5")
    assert record.total_assets == Decimal("5000")
    assert record.debt == Decimal("800")
    assert record.operating_income is None
    assert record.ebitda is None
    assert record.cash_flow is None
    assert record.source_url.endswith("example.xml")


def test_shareholding_xbrl_reads_available_percentages() -> None:
    xml = """
    <xbrl>
      <ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="ShareholdingOfPromoterAndPromoterGroup_ContextI">0.5031</ShareholdingAsAPercentageOfTotalNumberOfShares>
      <ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="InstitutionsForeign_ContextI">0.2214</ShareholdingAsAPercentageOfTotalNumberOfShares>
      <ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="InstitutionsDomestic_ContextI">0.1687</ShareholdingAsAPercentageOfTotalNumberOfShares>
    </xbrl>
    """
    holding = parse_shareholding_xbrl(
        xml,
        symbol="RELIANCE",
        exchange="NSE",
        as_of_date=date(2026, 9, 30),
        source="nse",
        source_url="https://nsearchives.nseindia.com/shp.xml",
        publication_date=date(2026, 10, 5),
    )
    assert holding.promoter_holding == Decimal("50.3100")
    assert holding.fii_holding == Decimal("22.1400")
    assert holding.dii_holding == Decimal("16.8700")


def test_bse_subject_period_parser() -> None:
    assert _period_end_from_subject("Unaudited results for quarter ended September 30, 2026") == date(2026, 9, 30)
    assert _period_end_from_subject("Financial results for the quarter ended 30 June 2026") == date(2026, 6, 30)


class FakeHttp:
    def __init__(self) -> None:
        self.warmed = False

    def warmup(self, url: str) -> None:
        self.warmed = True

    def get_json(self, url: str, *, headers=None):
        if "integrated-filing-results" in url:
            return {
                "data": [
                    {
                        "qe_Date": "30-Sep-2026",
                        "fromDate": "01-Jul-2026",
                        "consolidated": "Consolidated",
                        "type": "Integrated Filing- Financials",
                        "broadcast_Date": "18-Oct-2026",
                        "xbrl": "https://nsearchives.nseindia.com/corporate/xbrl/INDAS_TEST.xml",
                    }
                ],
                "totalCount": 1,
            }
        if "corporates-financial-results" in url and "Quarterly" in url:
            return [
                {
                    "toDate": "30-Sep-2026",
                    "fromDate": "01-Jul-2026",
                    "consolidated": "Consolidated",
                    "period": "Quarterly",
                    "filingDate": "18-Oct-2026",
                    "xbrl": "https://nsearchives.nseindia.com/corporate/xbrl/INDAS_TEST.xml",
                }
            ]
        if "corporates-financial-results" in url:
            return []
        if "corporate-share-holdings-master" in url:
            return [
                {
                    "date": "30-Sep-2026",
                    "pr_and_prgrp": "50.31",
                    "xbrl": "https://nsearchives.nseindia.com/corporate/xbrl/SHP_TEST.xml",
                    "broadcastDate": "05-Oct-2026",
                }
            ]
        raise RuntimeError(f"unexpected json url {url}")

    def get_text(self, url: str, *, headers=None) -> str:
        if url.endswith("INDAS_TEST.xml"):
            return """
            <xbrl>
              <context id="OneD"><period><startDate>2026-07-01</startDate><endDate>2026-09-30</endDate></period></context>
              <RevenueFromOperations contextRef="OneD">235600</RevenueFromOperations>
              <ProfitLossForPeriod contextRef="OneD">19340</ProfitLossForPeriod>
            </xbrl>
            """
        if url.endswith("SHP_TEST.xml"):
            return """
            <xbrl>
              <ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="ShareholdingOfPromoterAndPromoterGroup_ContextI">0.5031</ShareholdingAsAPercentageOfTotalNumberOfShares>
              <ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="InstitutionsDomestic_ContextI">0.1687</ShareholdingAsAPercentageOfTotalNumberOfShares>
            </xbrl>
            """
        raise RuntimeError(f"unexpected text url {url}")


def test_nse_connector_uses_mocked_filings_and_does_not_invent_missing_fields() -> None:
    connector = FilingConnector(http=FakeHttp())
    result = connector.fetch("RELIANCE", "NSE")
    assert result.records
    record = result.records[0]
    assert record.revenue == Decimal("235600")
    assert record.net_profit == Decimal("19340")
    assert record.operating_income is None
    assert record.source_url.endswith("INDAS_TEST.xml")
    assert record.publication_date == date(2026, 10, 18)
    assert result.shareholding[0].promoter_holding == Decimal("50.31")
    assert result.shareholding[0].dii_holding == Decimal("16.8700")
    assert result.upload_required is False


class FailingHttp(FakeHttp):
    def get_json(self, url: str, *, headers=None):
        raise RuntimeError("exchange unavailable")

    def get_text(self, url: str, *, headers=None) -> str:
        raise RuntimeError("exchange unavailable")


def test_connector_requests_upload_when_automatic_retrieval_fails() -> None:
    connector = FilingConnector(http=FailingHttp())
    result = connector.fetch("RELIANCE", "NSE")
    assert result.records == []
    assert result.upload_required is True
    assert result.errors
