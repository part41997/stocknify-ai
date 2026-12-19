"""BSE public filing connector for announcements, results metadata, and shareholding."""

from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

from app.core.config import Settings, get_settings
from app.fundamentals.http import FilingHttpClient
from app.fundamentals.normalize import apply_derived_metrics
from app.fundamentals.numbers import parse_decimal
from app.fundamentals.periods import detect_period, parse_date
from app.fundamentals.types import FilingFetchResult, FinancialRecord, ShareholdingRecord
from app.fundamentals.xbrl import parse_shareholding_xbrl


class BseFilingClient:
    source = "bse"

    def __init__(self, http: FilingHttpClient, settings: Settings | None = None) -> None:
        self.http = http
        self.settings = settings or get_settings()

    def _headers(self) -> dict[str, str]:
        return {"Referer": f"{self.settings.bse_base_url}/"}

    def resolve_scrip_code(self, symbol: str) -> str | None:
        url = f"{self.settings.bse_api_url}/BseIndiaAPI/api/Suggest/w?Type=EQ&text={quote(symbol.upper())}"
        try:
            payload = self.http.get_json(url, headers=self._headers())
        except Exception:  # noqa: BLE001
            return None
        rows = payload if isinstance(payload, list) else payload.get("Table") or payload.get("data") or []
        for row in rows:
            code = row.get("scrip_cd") or row.get("SCRIP_CD") or row.get("ScripCode") or row.get("scripcode")
            name = str(row.get("scrip_id") or row.get("SCRIP_ID") or row.get("shortName") or "").upper()
            if code and (not name or name == symbol.upper() or symbol.upper() in str(row).upper()):
                return str(code)
        if rows:
            code = rows[0].get("scrip_cd") or rows[0].get("SCRIP_CD") or rows[0].get("scripcode")
            return str(code) if code else None
        return None

    def fetch(self, symbol: str, exchange: str = "BSE", *, scrip_code: str | None = None) -> FilingFetchResult:
        records: list[FinancialRecord] = []
        holdings: list[ShareholdingRecord] = []
        sources: list[dict[str, Any]] = []
        errors: list[str] = []
        code = scrip_code or self.resolve_scrip_code(symbol)
        if not code:
            return FilingFetchResult([], [], [], [f"Unable to resolve BSE scrip code for {symbol}"], True)

        today = date.today()
        start = today - timedelta(days=800)
        ann_url = (
            f"{self.settings.bse_api_url}/BseIndiaAPI/api/AnnSubCategoryGetData/w"
            f"?pageno=1&strCat=Result&strPrevDate={start.strftime('%Y%m%d')}"
            f"&strToDate={today.strftime('%Y%m%d')}&strScrip={code}"
            f"&strSearch=P&strType=C&subcategory=-1"
        )
        try:
            payload = self.http.get_json(ann_url, headers=self._headers())
            rows = payload.get("Table") or []
            sources.append({"exchange": "BSE", "kind": "financial_results", "url": ann_url, "scrip_code": code})
            records.extend(self._parse_result_rows(rows, symbol, exchange))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"BSE financial results unavailable: {exc}")

        shp_url = (
            f"{self.settings.bse_api_url}/BseIndiaAPI/api/Corp_Shareholding_ng/w"
            f"?scripcode={code}&flag=0&indtype="
        )
        try:
            payload = self.http.get_json(shp_url, headers=self._headers())
            rows = payload.get("Table") or []
            sources.append({"exchange": "BSE", "kind": "shareholding", "url": shp_url, "scrip_code": code})
            holdings.extend(self._parse_shareholding_rows(rows, symbol, exchange, errors))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"BSE shareholding unavailable: {exc}")

        usable = [record for record in records if record.revenue is not None or record.net_profit is not None]
        return FilingFetchResult(
            records=records,
            shareholding=holdings,
            sources=sources,
            errors=errors,
            upload_required=not usable,
        )

    def _parse_result_rows(self, rows: list[dict[str, Any]], symbol: str, exchange: str) -> list[FinancialRecord]:
        records: list[FinancialRecord] = []
        for row in rows:
            subject = str(row.get("NEWSSUB") or row.get("HEADLINE") or "")
            period_end = parse_date(row.get("News_submission_dt") or row.get("DT_TM"))
            # Prefer an explicit quarter-end if the subject contains one; otherwise keep the announcement date out of period_end.
            extracted = _period_end_from_subject(subject)
            if extracted is None:
                continue
            period_end = extracted
            hint = "annual" if "year ended" in subject.lower() or "annual" in subject.lower() else "quarterly"
            statement = "consolidated" if "consolidated" in subject.lower() else "standalone"
            period_type, fiscal_year, fiscal_quarter = detect_period(period_end, period_hint=hint)
            attachment = row.get("ATTACHMENTNAME")
            source_url = None
            if attachment:
                source_url = f"{self.settings.bse_base_url}/xml-data/corpfiling/AttachLive/{attachment}"
            publication = parse_date(row.get("NEWS_DT") or row.get("DT_TM") or row.get("News_submission_dt"))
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
                raw_payload=row,
            )
            records.append(apply_derived_metrics(record))
        return records

    def _parse_shareholding_rows(
        self,
        rows: list[dict[str, Any]],
        symbol: str,
        exchange: str,
        errors: list[str],
    ) -> list[ShareholdingRecord]:
        holdings: list[ShareholdingRecord] = []
        ordered = sorted(rows, key=lambda row: parse_date(row.get("EndDate") or row.get("DisplayDT")) or date.min, reverse=True)
        for row in ordered[:8]:
            as_of = parse_date(row.get("EndDate") or row.get("DisplayDT"))
            if as_of is None:
                continue
            attachment = row.get("XBRLAttachment")
            source_url = f"{self.settings.bse_base_url}{attachment}" if attachment else None
            publication = parse_date(row.get("D") or row.get("broadcastTime"))
            holding = ShareholdingRecord(
                symbol=symbol.upper(),
                exchange=exchange.upper(),
                as_of_date=as_of,
                promoter_holding=parse_decimal(row.get("Promoter") or row.get("PROMOTER")),
                fii_holding=parse_decimal(row.get("FII") or row.get("Fii")),
                dii_holding=parse_decimal(row.get("DII") or row.get("Dii")),
                source=self.source,
                source_url=source_url,
                publication_date=publication,
                raw_payload=row,
            )
            if source_url and int(row.get("IsXBRL") or 0) == 1:
                try:
                    payload = self.http.get_text(source_url, headers=self._headers())
                    parsed = parse_shareholding_xbrl(
                        payload,
                        symbol=symbol,
                        exchange=exchange,
                        as_of_date=as_of,
                        source=self.source,
                        source_url=source_url,
                        publication_date=publication,
                    )
                    holding.promoter_holding = parsed.promoter_holding or holding.promoter_holding
                    holding.fii_holding = parsed.fii_holding or holding.fii_holding
                    holding.dii_holding = parsed.dii_holding or holding.dii_holding
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"BSE shareholding XBRL parse failed for {as_of}: {exc}")
            holdings.append(holding)
        return holdings


def _period_end_from_subject(subject: str) -> date | None:
    months = {
        "january": 1,
        "february": 2,
        "march": 3,
        "april": 4,
        "may": 5,
        "june": 6,
        "july": 7,
        "august": 8,
        "september": 9,
        "october": 10,
        "november": 11,
        "december": 12,
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "sept": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    }
    tokens = subject.replace(",", " ").replace("-", " ").split()
    for index, token in enumerate(tokens):
        month = months.get(token.lower())
        if month is None:
            continue
        day = 30
        year = None
        if index > 0 and tokens[index - 1].isdigit() and len(tokens[index - 1]) <= 2:
            day = int(tokens[index - 1])
        elif index + 1 < len(tokens) and tokens[index + 1].isdigit() and len(tokens[index + 1]) <= 2:
            day = int(tokens[index + 1])
        for candidate in tokens[index + 1 : index + 3]:
            if candidate.isdigit() and len(candidate) == 4:
                year = int(candidate)
                break
        if year is None and index > 0 and tokens[index - 1].isdigit() and len(tokens[index - 1]) == 4:
            year = int(tokens[index - 1])
        if year and 1990 <= year <= 2100 and 1 <= day <= 31:
            try:
                return date(year, month, day)
            except ValueError:
                return None
    return parse_date(subject)
