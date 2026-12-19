"""Build an evidence-backed research report. Ollama never edits ML probabilities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.ollama import interpret_with_ollama, ollama_status
from app.services.ollama_service import OllamaService

UTC = timezone.utc
DISCLAIMER = (
    "This report uses collected market data, filings, news, and model estimates. "
    "Probabilities come only from the trained prediction models. "
    "They are not guaranteed and are not investment advice."
)
PROBABILITY_KEYS = {
    "up_probability",
    "down_probability",
    "neutral_probability",
    "probability_up",
    "probability_down",
    "probability_flat",
}


class ResearchReportBuilder:
    def __init__(self, ollama: OllamaService | None = None) -> None:
        self.ollama = ollama

    async def build(self, bundle: dict[str, Any]) -> dict[str, Any]:
        predictions = locked_predictions(bundle.get("predictions") or {})
        evidence = collect_evidence(bundle, predictions)
        explanations = {
            "news_summary": news_explanation(bundle.get("news") or {}),
            "financial_changes": financial_explanation(bundle.get("financials") or {}),
            "technical_signals": technical_explanation(bundle.get("technical") or {}),
            "prediction_reasoning": prediction_explanation(predictions, bundle),
        }
        llm_status = "unavailable"
        if self.ollama is not None:
            llm_status = await ollama_status(self.ollama)
            if llm_status == "ok":
                explanations = await self._apply_ollama(explanations, bundle, predictions)
        report = {
            "symbol": bundle.get("symbol"),
            "exchange": bundle.get("exchange"),
            "company_name": (bundle.get("stock") or {}).get("name"),
            "generated_at": datetime.now(tz=UTC).isoformat(),
            "stock": bundle.get("stock"),
            "market": bundle.get("market"),
            "financials": _trim_financials(bundle.get("financials") or {}),
            "news": _trim_news(bundle.get("news") or {}),
            "social": _trim_social(bundle.get("social") or {}),
            "technical": bundle.get("technical"),
            "validation": bundle.get("validation"),
            "predictions": predictions,
            "explanations": explanations,
            "evidence": evidence,
            "coverage": (bundle.get("validation") or {}).get("coverage"),
            "freshness": (bundle.get("validation") or {}).get("freshness"),
            "warnings": (bundle.get("validation") or {}).get("warnings") or [],
            "llm_status": llm_status,
            "disclaimer": DISCLAIMER,
        }
        report["summary"] = explanations["news_summary"]["text"]
        return report

    async def _apply_ollama(
        self,
        explanations: dict[str, Any],
        bundle: dict[str, Any],
        predictions: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = (
            "You explain Indian equity research using ONLY the supplied evidence. "
            "Return JSON with keys news_summary, financial_changes, technical_signals, prediction_reasoning. "
            "Each value is an object with text and evidence_ids. "
            "Do not invent numbers, articles, or sources. "
            "Do not generate, modify, round, or restate any ML probability. "
            "If you mention a prediction, refer only to the locked model direction already provided.\n\n"
            f"EVIDENCE: {collect_evidence(bundle, predictions)}\n"
            f"LOCKED_PREDICTIONS: {predictions}\n"
            f"CURRENT_EXPLANATIONS: {explanations}"
        )
        result = await interpret_with_ollama(self.ollama, prompt)  # type: ignore[arg-type]
        data = result.get("data") if result.get("status") == "ok" else None
        if not isinstance(data, dict):
            return explanations
        cleaned = strip_probability_fields(data)
        updated = dict(explanations)
        for key in ("news_summary", "financial_changes", "technical_signals", "prediction_reasoning"):
            candidate = cleaned.get(key)
            text = _explanation_text(candidate)
            if text:
                updated[key] = {
                    **explanations[key],
                    "text": text,
                    "method": "ollama",
                }
        return updated


def locked_predictions(payload: dict[str, Any]) -> dict[str, Any]:
    """Copy model probabilities exactly. Downstream text cannot change them."""

    locked = {
        "status": payload.get("status"),
        "disclaimer": payload.get("disclaimer"),
        "intraday": _lock_horizon(payload.get("intraday"), (payload.get("details") or {}).get("intraday")),
        "swing": _lock_horizon(payload.get("swing"), (payload.get("details") or {}).get("swing")),
    }
    return locked


def strip_probability_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: strip_probability_fields(item)
            for key, item in value.items()
            if key not in PROBABILITY_KEYS
        }
    if isinstance(value, list):
        return [strip_probability_fields(item) for item in value]
    return value


def collect_evidence(bundle: dict[str, Any], predictions: dict[str, Any]) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    market = bundle.get("market") or {}
    if market.get("latest_daily_at"):
        evidence.append(
            {
                "id": "market-latest",
                "statement": f"Latest daily candle is {market.get('latest_daily_at')}.",
                "source": market.get("provider") or "market_data",
                "url": None,
            }
        )
    financials = bundle.get("financials") or {}
    for record in ((financials.get("consolidated") or {}).get("records") or financials.get("standalone", {}).get("records") or [])[-2:]:
        evidence.append(
            {
                "id": f"financial-{record.get('period_end')}",
                "statement": (
                    f"Reported revenue {record.get('revenue')} and net profit {record.get('net_profit')} "
                    f"for period ending {record.get('period_end')}."
                ),
                "source": "exchange_filing",
                "url": record.get("source_url"),
            }
        )
    news = bundle.get("news") or {}
    for index, article in enumerate((news.get("important_news") or news.get("articles") or [])[:8]):
        evidence.append(
            {
                "id": f"news-{index}",
                "statement": article.get("title"),
                "source": article.get("publisher") or "google_news_rss",
                "url": article.get("url") or article.get("article_url"),
                "published_at": article.get("published_at"),
            }
        )
    social = bundle.get("social") or {}
    for index, post in enumerate((social.get("posts") or [])[:5]):
        evidence.append(
            {
                "id": f"social-{index}",
                "statement": post.get("text"),
                "source": post.get("platform") or "social",
                "url": post.get("url"),
                "claim_status": "unverified_social_claim",
            }
        )
    technical = bundle.get("technical") or {}
    for index, item in enumerate(technical.get("supporting_evidence") or []):
        evidence.append(
            {
                "id": f"technical-{index}",
                "statement": item,
                "source": "technical_engine",
                "url": None,
                "as_of": technical.get("as_of"),
            }
        )
    for horizon in ("intraday", "swing"):
        item = predictions.get(horizon) or {}
        if item.get("direction"):
            evidence.append(
                {
                    "id": f"prediction-{horizon}",
                    "statement": (
                        f"Locked {horizon} model direction is {item.get('direction')} "
                        f"with up={item.get('up_probability')}, down={item.get('down_probability')}, "
                        f"neutral={item.get('neutral_probability')}."
                    ),
                    "source": "prediction_engine",
                    "url": None,
                }
            )
    return evidence


def news_explanation(news: dict[str, Any]) -> dict[str, Any]:
    articles = news.get("important_news") or news.get("articles") or []
    if news.get("summary"):
        text = str(news["summary"])
        method = news.get("summary_method") or "news_agent"
    elif articles:
        headlines = "; ".join(str(article.get("title")) for article in articles[:5] if article.get("title"))
        text = f"Collected headlines: {headlines}"
        method = "extractive_from_collected_headlines"
    else:
        text = "No company news articles were collected."
        method = "unavailable"
    return {
        "text": text,
        "method": method,
        "sources": [
            {"title": article.get("title"), "url": article.get("url") or article.get("article_url")}
            for article in articles[:8]
        ],
    }


def financial_explanation(financials: dict[str, Any]) -> dict[str, Any]:
    revenue = ((financials.get("revenue_trend") or {}).get("series")) or []
    profit = ((financials.get("profit_trend") or {}).get("series")) or []
    if not revenue and not profit:
        return {
            "text": "Financial changes cannot be explained because quarterly filings were not available.",
            "method": "unavailable",
            "sources": [],
        }
    parts = []
    sources = []
    if revenue:
        latest = revenue[-1]
        parts.append(
            f"Latest revenue is {latest.get('value')} with QoQ change {latest.get('qoq_growth_pct')}% "
            f"and YoY change {latest.get('yoy_growth_pct')}%."
        )
        sources.append({"period_end": latest.get("period_end"), "url": latest.get("source_url")})
    if profit:
        latest = profit[-1]
        parts.append(
            f"Latest net profit is {latest.get('value')} with QoQ change {latest.get('qoq_growth_pct')}% "
            f"and YoY change {latest.get('yoy_growth_pct')}%."
        )
        sources.append({"period_end": latest.get("period_end"), "url": latest.get("source_url")})
    return {"text": " ".join(parts), "method": "reported_filing_changes", "sources": sources}


def technical_explanation(technical: dict[str, Any]) -> dict[str, Any]:
    if technical.get("status") != "ok":
        return {
            "text": "Technical signals were not explained because indicator history is incomplete.",
            "method": "unavailable",
            "sources": [],
        }
    evidence = technical.get("supporting_evidence") or []
    score = technical.get("technical_score")
    text = f"Technical score is {score}. " + " ".join(str(item) for item in evidence[:4])
    return {
        "text": text.strip(),
        "method": "indicator_evidence",
        "sources": [{"as_of": technical.get("as_of"), "interval": technical.get("interval")}],
    }


def prediction_explanation(predictions: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    parts = []
    for horizon in ("intraday", "swing"):
        item = predictions.get(horizon) or {}
        if item.get("direction"):
            parts.append(
                f"The {horizon} model direction is {item['direction']} using locked probabilities "
                f"up {item.get('up_probability')}, down {item.get('down_probability')}, "
                f"neutral {item.get('neutral_probability')}."
            )
        elif item.get("status"):
            parts.append(f"The {horizon} prediction status is {item.get('status')} ({item.get('reason')}).")
    if not parts:
        parts.append("The prediction engine did not return model probabilities.")
    technical = bundle.get("technical") or {}
    if technical.get("technical_score") is not None:
        parts.append(f"Technical score supporting context is {technical.get('technical_score')}.")
    return {
        "text": " ".join(parts),
        "method": "locked_model_output",
        "sources": [{"source": "prediction_engine"}],
    }


def _lock_horizon(public: dict[str, Any] | None, details: dict[str, Any] | None) -> dict[str, Any]:
    source = public or details or {}
    locked = {
        "status": source.get("status") or ("ok" if source.get("direction") else None),
        "reason": source.get("reason"),
        "detail": source.get("detail"),
        "direction": source.get("direction"),
        "up_probability": source.get("up_probability"),
        "down_probability": source.get("down_probability"),
        "neutral_probability": source.get("neutral_probability"),
        "model_version": (details or {}).get("model_version") or source.get("model_version"),
        "as_of": (details or {}).get("as_of") or source.get("as_of"),
    }
    return locked


def _trim_financials(financials: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": financials.get("symbol"),
        "statement_type_used": financials.get("statement_type_used"),
        "fundamental_score": financials.get("fundamental_score"),
        "revenue_trend": financials.get("revenue_trend"),
        "profit_trend": financials.get("profit_trend"),
        "margin_trend": financials.get("margin_trend"),
        "financial_strengths": financials.get("financial_strengths"),
        "financial_weaknesses": financials.get("financial_weaknesses"),
        "important_risks": financials.get("important_risks"),
        "missing_fields": financials.get("missing_fields"),
        "returns": financials.get("returns"),
        "retrieval": financials.get("retrieval"),
        "standalone": {"quarters_compared": (financials.get("standalone") or {}).get("quarters_compared")},
        "consolidated": {"quarters_compared": (financials.get("consolidated") or {}).get("quarters_compared")},
    }


def _trim_news(news: dict[str, Any]) -> dict[str, Any]:
    return {
        "collection_status": news.get("collection_status") or news.get("status"),
        "summary": news.get("summary"),
        "counts": news.get("counts"),
        "source_status": news.get("source_status"),
        "important_news": news.get("important_news") or (news.get("articles") or [])[:8],
        "errors": news.get("errors"),
        "generated_at": news.get("generated_at"),
        "llm_status": news.get("llm_status"),
    }


def _trim_social(social: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": social.get("status") or "ok",
        "disclaimer": social.get("disclaimer"),
        "claims_verified": False,
        "counts": social.get("counts"),
        "source_status": social.get("source_status"),
        "sentiment_percentages": social.get("sentiment_percentages"),
        "posts": (social.get("posts") or [])[:8],
        "generated_at": social.get("generated_at"),
        "llm_status": social.get("llm_status"),
        "error": social.get("error") or social.get("detail"),
    }


def _explanation_text(candidate: Any) -> str | None:
    if isinstance(candidate, str) and candidate.strip():
        return candidate.strip()
    if isinstance(candidate, dict):
        text = candidate.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return None
