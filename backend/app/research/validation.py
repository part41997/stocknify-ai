"""Validate research coverage, freshness, and critical missing inputs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

UTC = timezone.utc
CORE_AGENTS = ("stock", "financials", "news", "technical", "prediction")


class ValidationAgent:
    def validate(self, bundle: dict[str, Any]) -> dict[str, Any]:
        warnings: list[str] = []
        coverage: dict[str, Any] = {}
        freshness: dict[str, Any] = {}

        stock = bundle.get("stock") or {}
        market = bundle.get("market") or {}
        financials = bundle.get("financials") or {}
        news = bundle.get("news") or {}
        social = bundle.get("social") or {}
        technical = bundle.get("technical") or {}
        predictions = bundle.get("predictions") or {}

        coverage["stock"] = _coverage_status(stock.get("status") == "ok", stock.get("status"))
        daily_count = int(market.get("daily_candles") or 0)
        coverage["market_data"] = "ok" if daily_count > 0 else "missing"
        freshness["market_data"] = {
            "latest_daily_at": market.get("latest_daily_at"),
            "daily_candles": daily_count,
            "stale": bool(market.get("daily_stale")),
        }
        if daily_count == 0:
            warnings.append("Critical: daily price history is missing, so technicals and predictions cannot be trusted.")
        elif market.get("daily_stale"):
            warnings.append("Daily price history is stale relative to the allowed delay.")

        financial_records = _financial_record_count(financials)
        coverage["financials"] = "ok" if financial_records else "missing"
        freshness["financials"] = {"records": financial_records, "statement_type": financials.get("statement_type_used")}
        if financial_records == 0:
            warnings.append("Critical: company financials are missing. Fundamental conclusions are incomplete.")

        news_count = int((news.get("counts") or {}).get("unique") or len(news.get("articles") or []))
        news_status = news.get("collection_status") or news.get("status")
        coverage["news"] = "ok" if news_count else ("unavailable" if news_status in {"unavailable", "failed"} else "missing")
        freshness["news"] = {
            "articles": news_count,
            "generated_at": news.get("generated_at"),
            "collection_status": news_status,
        }
        if news_count == 0:
            warnings.append("Company news is missing or the news source was unavailable.")

        social_posts = int((social.get("counts") or {}).get("unique") or len(social.get("posts") or []))
        social_sources = social.get("source_status") or {}
        unavailable_social = [
            name
            for name, meta in social_sources.items()
            if (meta or {}).get("status") in {"unavailable", "access_denied", "not_configured"}
        ]
        if social.get("status") in {"unavailable", "failed"}:
            coverage["social"] = "unavailable"
        elif social_posts:
            coverage["social"] = "ok"
        elif unavailable_social:
            coverage["social"] = "unavailable"
        else:
            coverage["social"] = "missing"
        freshness["social"] = {
            "posts": social_posts,
            "generated_at": social.get("generated_at"),
            "unavailable_sources": unavailable_social,
        }
        if unavailable_social:
            warnings.append(
                "Social source unavailable: " + ", ".join(unavailable_social) + ". Other research continued."
            )
        if social_posts:
            warnings.append("Social posts are unverified public discussion and are not treated as confirmed facts.")

        technical_status = technical.get("status")
        coverage["technical"] = "ok" if technical_status == "ok" else (technical_status or "missing")
        freshness["technical"] = {"as_of": technical.get("as_of"), "status": technical_status}
        if technical_status != "ok":
            warnings.append("Technical indicators could not be calculated from complete history.")

        prediction_status = predictions.get("status")
        coverage["prediction"] = prediction_status or "missing"
        freshness["prediction"] = {
            "intraday_as_of": ((predictions.get("details") or {}).get("intraday") or {}).get("as_of"),
            "swing_as_of": ((predictions.get("details") or {}).get("swing") or {}).get("as_of"),
        }
        if prediction_status not in {"ok", "partial"}:
            warnings.append("Prediction engine did not return model probabilities for every horizon.")

        coverage["ollama"] = bundle.get("llm_status") or "unavailable"
        if coverage["ollama"] != "ok":
            warnings.append("Ollama is unavailable. Summaries use collected evidence only and do not invent facts.")

        critical_missing = daily_count == 0 or stock.get("status") != "ok"
        core_failed = [
            name
            for name, value in coverage.items()
            if name in CORE_AGENTS and value not in {"ok", "partial"}
        ]
        if financial_records == 0:
            core_failed.append("financials")
        return {
            "agent": "validation",
            "status": "failed" if critical_missing else ("partial" if core_failed or coverage["news"] != "ok" else "ok"),
            "generated_at": datetime.now(tz=UTC).isoformat(),
            "coverage": coverage,
            "freshness": freshness,
            "warnings": _unique(warnings),
            "critical_missing": critical_missing,
            "core_gaps": _unique(core_failed),
        }


def _coverage_status(ok: bool, raw: str | None) -> str:
    if ok:
        return "ok"
    return raw or "missing"


def _financial_record_count(financials: dict[str, Any]) -> int:
    standalone = ((financials.get("standalone") or {}).get("records")) or []
    consolidated = ((financials.get("consolidated") or {}).get("records")) or []
    return max(len(standalone), len(consolidated), len(financials.get("annual_records") or []))


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered
