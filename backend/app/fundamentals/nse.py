"""NSE public filing connector for results, XBRL statements, and shareholding."""

from datetime import date
from typing import Any
from urllib.parse import quote

from app.core.config import Settings, get_settings
from app.fundamentals.http import FilingHttpClient
from app.fundamentals.normalize import apply_derived_metrics
from app.fundamentals.numbers import parse_decimal
from app.fundamentals.periods import detect_period, parse_date, parse_datetime
from app.fundamentals.types import FilingFetchResult, FinancialRecord, ShareholdingRecord
from app.fundamentals.xbrl import parse_financial_xbrl, parse_shareholding_xbrl


class NseFilingClient:
    source = "nse"

    def __init__(self, http: FilingHttpClient, settings: Settings | None = None) -> None:
        self.http = http
        self.settings = settings or get_settings()
        self._warmed = False

    def _headers(self) -> dict[str, str]:
        return {"Referer": f"{self.settings.nse_base_url}/"}

    def _ensure_session(self) -> None:
        if not self._warmed:
            self.http.warmup(self.settings.nse_base_url)
            self._warmed = True

    def fetch(self, symbol: str, exchange: str = "NSE", *, limit: int = 12) -> FilingFetchResult:
        self._ensure_session()
        records: list[FinancialRecord] = []
        holdings: list[ShareholdingRecord] = []
        sources: list[dict[str, Any]] = []
        errors: list[str] = []

        integrated_rows = self._fetch_integrated_results(symbol, errors, sources)
        if integrated_rows:
            records.extend(self._parse_result_rows(integrated_rows, symbol, exchange, "Quarterly", limit, errors))
        else:
            for period in ("Quarterly", "Annual"):
                url = (
                    f"{self.settings.nse_base_url}/api/corporates-financial-results"
                    f"?index=equities&symbol={quote(symbol.upper())}&period={period}"
                )
                try:
                    payload = self.http.get_json(url, headers=self._headers())
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"NSE {period.lower()} results unavailable: {exc}")
                    continue
                rows = payload if isinstance(payload, list) else payload.get("data") or payload.get("results") or []
                sources.append({"exchange": "NSE", "kind": f"financial_results_{period.lower()}", "url": url})
                records.extend(self._parse_result_rows(rows, symbol, exchange, period, limit, errors))

        shp_url = (
            f"{self.settings.nse_base_url}/api/corporate-share-holdings-master"
            f"?index=equities&symbol={quote(symbol.upper())}"
        )
        try:
            shp_payload = self.http.get_json(shp_url, headers=self._headers())
            shp_rows = shp_payload if isinstance(shp_payload, list) else shp_payload.get("data") or []
            sources.append({"exchange": "NSE", "kind": "shareholding", "url": shp_url})
            holdings.extend(self._parse_shareholding_rows(shp_rows, symbol, exchange, errors))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"NSE shareholding unavailable: {exc}")

        usable = [record for record in records if record.revenue is not None or record.net_profit is not None]
        return FilingFetchResult(
            records=records,
            shareholding=holdings,
            sources=sources,
            errors=errors,
            upload_required=not usable,
        )

    def _fetch_integrated_results(
        self,
        symbol: str,
        errors: list[str],
        sources: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        page = 1
        total = None
        while page <= 3:
            url = (
                f"{self.settings.nse_base_url}/api/integrated-filing-results"
                f"?index=equities&symbol={quote(symbol.upper())}&page={page}&size=20"
            )
            try:
                payload = self.http.get_json(url, headers=self._headers())
            except Exception as exc:  # noqa: BLE001
                errors.append(f"NSE integrated filings unavailable: {exc}")
                return rows
            batch = payload.get("data") if isinstance(payload, dict) else payload
            if not batch:
                break
            rows.extend(batch)
            total = payload.get("totalCount") if isinstance(payload, dict) else None
            sources.append({"exchange": "NSE", "kind": "integrated_filing_results", "url": url})
            if total is not None and len(rows) >= int(total):
                break
            if len(batch) < 20:
                break
            page += 1
        financial_rows = []
        for row in rows:
            filing_type = str(row.get("type") or "")
            if "Financial" not in filing_type:
                continue
            financial_rows.append(
                {
                    **row,
                    "toDate": row.get("qe_Date") or row.get("toDate"),
                    "fromDate": row.get("fromDate"),
                    "filingDate": row.get("broadcast_Date") or row.get("filingDate"),
                    "period": "Quarterly",
                    "consolidated": row.get("consolidated") or "Standalone",
                }
            )
        return financial_rows

    def _parse_result_rows(
        self,
        rows: list[dict[str, Any]],
        symbol: str,
        exchange: str,
        period_hint: str,
        limit: int,
        errors: list[str],
    ) -> list[FinancialRecord]:
        parsed: list[FinancialRecord] = []
        seen: set[tuple[date, str]] = set()
        ordered = sorted(rows, key=lambda row: parse_date(row.get("toDate") or row.get("qe_Date")) or date.min, reverse=True)
        for row in ordered:
            period_end = parse_date(row.get("toDate") or row.get("qe_Date"))
            if period_end is None:
                continue
            statement = "consolidated" if str(row.get("consolidated") or "").lower().startswith("consol") else "standalone"
            key = (period_end, statement)
            if key in seen:
                continue
            seen.add(key)
            start = parse_date(row.get("fromDate"))
            period_type, fiscal_year, fiscal_quarter = detect_period(
                period_end,
                period_hint=str(row.get("period") or period_hint),
                start=start,
            )
            publication = parse_date(row.get("filingDate") or row.get("broadcast_Date"))
            filed_at = parse_datetime(row.get("filingDate") or row.get("broadcast_Date"))
            xbrl_url = _usable_xbrl_url(row.get("xbrl") or row.get("xbrl_url"))
            source_url = xbrl_url
            record = FinancialRecord(
                symbol=symbol.upper(),
                exchange=exchange.upper(),
                period_end=period_end,
                period_type=period_type,
                fiscal_year=fiscal_year,
                fiscal_quarter=fiscal_quarter,
                statement_type=statement,
                source=self.source,
                source_url=source_url,
                publication_date=publication,
                filed_at=filed_at,
                raw_payload=row,
            )
            if xbrl_url:
                try:
                    xml_text = self.http.get_text(str(xbrl_url), headers=self._headers())
                    record = parse_financial_xbrl(
                        xml_text,
                        symbol=symbol,
                        exchange=exchange,
                        statement_type=statement,
                        period_end=period_end,
                        period_type=period_type,
                        fiscal_year=fiscal_year,
                        fiscal_quarter=fiscal_quarter,
                        source=self.source,
                        source_url=str(xbrl_url),
                        publication_date=publication,
                    )
                    record.filed_at = filed_at
                    record.raw_payload = {**row, "parser": "xbrl"}
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"NSE XBRL parse failed for {period_end} {statement}: {exc}")
            parsed.append(apply_derived_metrics(record))
            if len(parsed) >= limit * 2:
                break
        return parsed

    def _parse_shareholding_rows(
        self,
        rows: list[dict[str, Any]],
        symbol: str,
        exchange: str,
        errors: list[str],
    ) -> list[ShareholdingRecord]:
        holdings: list[ShareholdingRecord] = []
        ordered = sorted(rows, key=lambda row: parse_date(row.get("date") or row.get("asOnDate")) or date.min, reverse=True)
        for row in ordered[:8]:
            as_of = parse_date(row.get("date") or row.get("asOnDate"))
            if as_of is None:
                continue
            publication = parse_date(row.get("broadcastDate") or row.get("submissionDate"))
            xbrl_url = _usable_xbrl_url(row.get("xbrl"))
            holding = ShareholdingRecord(
                symbol=symbol.upper(),
                exchange=exchange.upper(),
                as_of_date=as_of,
                promoter_holding=parse_decimal(row.get("pr_and_prgrp") or row.get("promoter")),
                public_holding=parse_decimal(row.get("public_val") or row.get("public")),
                source=self.source,
                source_url=str(xbrl_url) if xbrl_url else None,
                publication_date=publication,
                raw_payload=row,
            )
            if xbrl_url:
                try:
                    xml_text = self.http.get_text(str(xbrl_url), headers=self._headers())
                    parsed = parse_shareholding_xbrl(
                        xml_text,
                        symbol=symbol,
                        exchange=exchange,
                        as_of_date=as_of,
                        source=self.source,
                        source_url=str(xbrl_url),
                        publication_date=publication,
                    )
                    holding.promoter_holding = parsed.promoter_holding or holding.promoter_holding
                    holding.fii_holding = parsed.fii_holding
                    holding.dii_holding = parsed.dii_holding
                    holding.public_holding = parsed.public_holding or holding.public_holding
                    holding.raw_payload = {**row, "parser": "shp-xbrl"}
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"NSE shareholding XBRL parse failed for {as_of}: {exc}")
            holdings.append(holding)
        return holdings


def _usable_xbrl_url(value: Any) -> str | None:
    if not value:
        return None
    url = str(value).strip()
    if not url or url.endswith("/-") or url.endswith("-") or ".xml" not in url.lower():
        return None
    return url
