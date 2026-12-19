"""Independent news research agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.lexicon import classify_sentiment, detect_events, is_rumour
from app.research.news.rss import GoogleNewsRssClient, NewsFetchResult, NewsItem, NewsRssClient, build_news_queries
from app.research.ollama import interpret_with_ollama, ollama_status
from app.research.text import canonical_url, hours_ago, jaccard, normalize_text
from app.services.ollama_service import OllamaService

UTC = timezone.utc
DUPLICATE_TITLE_THRESHOLD = 0.86


class NewsResearchAgent:
    def __init__(
        self,
        rss_client: NewsRssClient | None = None,
        ollama: OllamaService | None = None,
    ) -> None:
        self.rss_client = rss_client or GoogleNewsRssClient()
        self.ollama = ollama

    async def research(
        self,
        symbol: str,
        company_name: str | None = None,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        current = now or datetime.now(tz=UTC)
        ticker = symbol.upper()
        name = (company_name or ticker).strip()
        source_status: dict[str, Any] = {}
        collected: list[NewsItem] = []
        errors: list[str] = []

        for window in ("24h", "7d"):
            for query in build_news_queries(ticker, name, window):
                result = await self.rss_client.fetch(query, window)
                _merge_source_status(source_status, result)
                if result.status != "ok":
                    if result.error:
                        errors.append(f"{query}: {result.error}")
                    continue
                collected.extend(result.items)

        unique, duplicates = deduplicate_articles(collected)
        analysed = [analyse_article(item, ticker, name, current) for item in unique]
        windows = {
            "24h": [article for article in analysed if _in_window(article, 24, current)],
            "7d": [article for article in analysed if _in_window(article, 24 * 7, current)],
        }
        major_events = [article for article in analysed if article["major_event"]]
        rumours = [article for article in analysed if article["unverified"]]
        important = [article for article in analysed if article["relevance"] >= 60 or article["major_event"]]
        important.sort(key=lambda row: (row["relevance"], row["published_at"] or ""), reverse=True)

        llm_status = "unavailable"
        summary = extractive_summary(ticker, important or analysed[:5])
        summary_method = "extractive_from_collected_headlines"
        if self.ollama is not None:
            llm_status = await ollama_status(self.ollama)
            if analysed:
                analysed, llm_status = await _apply_ollama_labels(self.ollama, analysed, llm_status)
                windows = {
                    "24h": [article for article in analysed if _in_window(article, 24, current)],
                    "7d": [article for article in analysed if _in_window(article, 24 * 7, current)],
                }
                major_events = [article for article in analysed if article["major_event"]]
                rumours = [article for article in analysed if article["unverified"]]
                important = [
                    article for article in analysed if article["relevance"] >= 60 or article["major_event"]
                ]
            if llm_status == "ok" and important:
                llm_summary = await _ollama_summary(self.ollama, ticker, name, important[:8])
                if llm_summary:
                    summary = llm_summary
                    summary_method = "ollama"

        overall_status = _overall_source_status(source_status)
        return {
            "agent": "news_research",
            "symbol": ticker,
            "company_name": name,
            "generated_at": current.isoformat(),
            "source_status": source_status or {"google_news_rss": {"status": overall_status}},
            "collection_status": overall_status,
            "errors": errors,
            "llm_status": llm_status,
            "summary_method": summary_method,
            "summary": summary if analysed else None,
            "counts": {
                "fetched": len(collected),
                "unique": len(analysed),
                "duplicates_removed": duplicates,
                "last_24h": len(windows["24h"]),
                "last_7d": len(windows["7d"]),
                "major_events": len(major_events),
                "rumours": len(rumours),
            },
            "windows": {
                "24h": windows["24h"],
                "7d": windows["7d"],
            },
            "articles": analysed,
            "major_events": major_events,
            "rumours": rumours,
            "important_news": important[:10],
            "notes": [
                "Article text is taken from Google News RSS. Missing fields stay empty.",
                "Rumour flags mark unverified language. They are not confirmed facts.",
            ],
        }


def analyse_article(item: NewsItem, symbol: str, company_name: str, now: datetime) -> dict[str, Any]:
    blob = f"{item.title} {item.description}"
    label, confidence = classify_sentiment(blob)
    events = detect_events(blob)
    rumour = is_rumour(blob)
    relevance = score_relevance(item, symbol, company_name, now)
    published = item.published_at.isoformat() if item.published_at else None
    return {
        "title": item.title,
        "description": item.description or None,
        "publisher": item.publisher,
        "url": item.url,
        "article_url": item.url,
        "publisher_homepage": (item.raw or {}).get("source_url"),
        "published_at": published,
        "window": item.window,
        "query": item.query,
        "sentiment": label,
        "sentiment_confidence": confidence,
        "sentiment_method": "lexicon",
        "relevance": relevance,
        "events": events,
        "major_event": bool(events) and relevance >= 50,
        "unverified": rumour,
        "claim_status": "unverified_rumour" if rumour else "reported",
        "duplicate_of": None,
    }


def score_relevance(item: NewsItem, symbol: str, company_name: str, now: datetime) -> int:
    title = normalize_text(item.title)
    description = normalize_text(item.description)
    score = 0
    symbol_token = normalize_text(symbol)
    name_tokens = [token for token in normalize_text(company_name).split() if len(token) > 2]
    if symbol_token and symbol_token in title.split():
        score += 45
    elif symbol_token and symbol_token in description.split():
        score += 25
    if name_tokens and all(token in title for token in name_tokens[:2]):
        score += 30
    elif name_tokens and any(token in title or token in description for token in name_tokens):
        score += 15
    age = hours_ago(item.published_at, now)
    if age is not None and age <= 24:
        score += 20
    elif age is not None and age <= 24 * 7:
        score += 10
    if item.publisher:
        score += 5
    if any(term in title for term in ("stock price", "quote history", "share price", "stock quote")):
        score -= 25
    return max(0, min(100, score))


def deduplicate_articles(items: list[NewsItem]) -> tuple[list[NewsItem], int]:
    unique: list[NewsItem] = []
    seen_urls: set[str] = set()
    duplicates = 0
    for item in items:
        url_key = canonical_url(item.url)
        title_key = headline_key(item.title)
        if url_key and url_key in seen_urls:
            duplicates += 1
            continue
        if any(headline_key(existing.title) == title_key for existing in unique):
            duplicates += 1
            continue
        if any(jaccard(headline_key(existing.title), title_key) >= DUPLICATE_TITLE_THRESHOLD for existing in unique):
            duplicates += 1
            continue
        if url_key:
            seen_urls.add(url_key)
        unique.append(item)
    return unique, duplicates


def headline_key(title: str) -> str:
    text = title.rsplit(" - ", 1)[0] if " - " in title else title
    return normalize_text(text)


def extractive_summary(symbol: str, articles: list[dict[str, Any]]) -> str | None:
    if not articles:
        return None
    headlines = [article["title"] for article in articles[:5] if article.get("title")]
    if not headlines:
        return None
    joined = "; ".join(headlines)
    return f"Collected headlines for {symbol}: {joined}"


def _in_window(article: dict[str, Any], hours: int, now: datetime) -> bool:
    published = article.get("published_at")
    if not published:
        return hours >= 24 * 7
    try:
        stamp = datetime.fromisoformat(published)
    except ValueError:
        return False
    age = hours_ago(stamp, now)
    return age is not None and 0 <= age <= hours


def _merge_source_status(store: dict[str, Any], result: NewsFetchResult) -> None:
    current = store.get(result.source)
    if current is None:
        store[result.source] = {
            "status": result.status,
            "error": result.error,
            "queries": list(result.queries),
            "items": len(result.items),
        }
        return
    current["queries"].extend(result.queries)
    current["items"] += len(result.items)
    if current["status"] == "ok" and result.status != "ok":
        current["status"] = "partial" if current["items"] else result.status
        current["error"] = result.error
    elif current["status"] != "ok" and result.status == "ok":
        current["status"] = "partial"


def _overall_source_status(source_status: dict[str, Any]) -> str:
    statuses = {entry.get("status") for entry in source_status.values()}
    if not statuses:
        return "unavailable"
    if statuses == {"ok"}:
        return "ok"
    if "ok" in statuses or "partial" in statuses:
        return "partial"
    if "access_denied" in statuses:
        return "access_denied"
    return "unavailable"


async def _apply_ollama_labels(
    ollama: OllamaService,
    articles: list[dict[str, Any]],
    llm_status: str,
) -> tuple[list[dict[str, Any]], str]:
    if llm_status != "ok":
        return articles, llm_status
    payload_items = [
        {"id": index, "title": article["title"], "description": article.get("description")}
        for index, article in enumerate(articles[:20])
    ]
    prompt = (
        "Classify each news item as positive, negative, or neutral for the mentioned company. "
        "Return JSON only: {\"items\": [{\"id\": 0, \"label\": \"neutral\", \"confidence\": 0.5}]}. "
        "Use only the provided text. Do not invent facts.\n"
        f"{payload_items}"
    )
    result = await interpret_with_ollama(ollama, prompt)
    if result["status"] != "ok" or not isinstance(result["data"], dict):
        return articles, result["status"]
    labels = {
        item.get("id"): item
        for item in result["data"].get("items", [])
        if isinstance(item, dict)
    }
    for index, article in enumerate(articles[:20]):
        interpreted = labels.get(index)
        if not interpreted:
            continue
        label = str(interpreted.get("label") or "").lower()
        if label in {"positive", "negative", "neutral"}:
            article["sentiment"] = label
            article["sentiment_method"] = "ollama"
            confidence = interpreted.get("confidence")
            if isinstance(confidence, (int, float)):
                article["sentiment_confidence"] = max(0.0, min(1.0, float(confidence)))
    return articles, "ok"


async def _ollama_summary(
    ollama: OllamaService,
    symbol: str,
    company_name: str,
    articles: list[dict[str, Any]],
) -> str | None:
    headlines = [
        {
            "title": article["title"],
            "publisher": article.get("publisher"),
            "url": article.get("url"),
            "sentiment": article.get("sentiment"),
            "unverified": article.get("unverified"),
        }
        for article in articles
    ]
    prompt = (
        f"Summarize the important news for {company_name} ({symbol}) using only these collected headlines. "
        "Do not invent events, numbers, or sources. Mention that rumours are unverified. "
        "Return JSON only: {\"summary\": \"...\"}.\n"
        f"{headlines}"
    )
    result = await interpret_with_ollama(ollama, prompt)
    if result["status"] != "ok" or not isinstance(result["data"], dict):
        return None
    summary = result["data"].get("summary")
    return str(summary).strip() if summary else None
