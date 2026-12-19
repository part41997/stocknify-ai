"""Independent social sentiment agent.

Social posts are public discussion, not verified facts.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from app.research.lexicon import classify_sentiment, is_promotional, is_rumour
from app.research.ollama import interpret_with_ollama, ollama_status
from app.research.social.base import SocialPlatformProvider, SocialPostRecord
from app.research.social.registry import get_social_providers
from app.research.text import canonical_url, hours_ago, jaccard, normalize_text, text_fingerprint
from app.services.ollama_service import OllamaService

UTC = timezone.utc
DISCLAIMER = (
    "Social-media and public-discussion claims are unverified. "
    "They are not treated as confirmed facts."
)
PLATFORM_RELIABILITY = {
    "reddit": 55,
    "public_rss": 50,
    "x": 40,
}
DUPLICATE_TEXT_THRESHOLD = 0.9


class SocialSentimentAgent:
    def __init__(
        self,
        providers: list[SocialPlatformProvider] | None = None,
        ollama: OllamaService | None = None,
    ) -> None:
        self.providers = providers if providers is not None else get_social_providers()
        self.ollama = ollama

    async def analyse(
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
        collected: list[SocialPostRecord] = []

        for provider in self.providers:
            result = await provider.search(ticker, name)
            source_status[result.platform] = {
                "status": result.status,
                "error": result.error,
                "query": result.query,
                "posts": len(result.posts),
            }
            if result.status in {"ok", "partial"}:
                collected.extend(result.posts)

        unique, duplicates = deduplicate_posts(collected)
        analysed = [analyse_post(post, current) for post in unique]
        analysed = mark_repeated_posts(analysed)

        llm_status = "unavailable"
        if self.ollama is not None:
            llm_status = await ollama_status(self.ollama)
            if analysed and llm_status == "ok":
                analysed, llm_status = await _apply_ollama_sentiment(self.ollama, analysed, llm_status)

        percentages = sentiment_percentages(analysed)
        volume = detect_abnormal_volume(analysed, current)
        promotional = [post for post in analysed if post["promotional"] or post["repeated"]]
        reliability = source_reliability(source_status, analysed)

        return {
            "agent": "social_sentiment",
            "symbol": ticker,
            "company_name": name,
            "generated_at": current.isoformat(),
            "disclaimer": DISCLAIMER,
            "claims_verified": False,
            "source_status": source_status,
            "llm_status": llm_status,
            "counts": {
                "fetched": len(collected),
                "unique": len(analysed),
                "duplicates_removed": duplicates,
                "promotional_or_repeated": len(promotional),
            },
            "sentiment_percentages": percentages,
            "abnormal_volume": volume,
            "source_reliability": reliability,
            "posts": analysed,
            "promotional_or_repeated": promotional,
            "notes": [
                DISCLAIMER,
                "Unavailable or denied sources are recorded and left empty.",
            ],
        }


def analyse_post(post: SocialPostRecord, now: datetime) -> dict[str, Any]:
    label, confidence = classify_sentiment(post.text)
    promotional = is_promotional(post.text)
    rumour = is_rumour(post.text)
    reliability = score_post_reliability(post.platform, promotional=promotional, rumour=rumour, repeated=False)
    published = post.published_at.isoformat() if post.published_at else None
    age = hours_ago(post.published_at, now)
    return {
        "platform": post.platform,
        "external_id": post.external_id,
        "url": post.url,
        "text": post.text,
        "published_at": published,
        "author": post.author,
        "engagement": post.engagement,
        "sentiment": label,
        "sentiment_confidence": confidence,
        "sentiment_method": "lexicon",
        "promotional": promotional,
        "repeated": False,
        "unverified": True,
        "rumour_language": rumour,
        "claim_status": "unverified_social_claim",
        "reliability_score": reliability,
        "age_hours": age,
    }


def deduplicate_posts(posts: list[SocialPostRecord]) -> tuple[list[SocialPostRecord], int]:
    unique: list[SocialPostRecord] = []
    seen_ids: set[tuple[str, str]] = set()
    seen_urls: set[str] = set()
    seen_text: set[str] = set()
    duplicates = 0
    for post in posts:
        identity = (post.platform, post.external_id)
        url_key = canonical_url(post.url)
        fingerprint = text_fingerprint(post.text)
        if identity in seen_ids or (url_key and url_key in seen_urls) or fingerprint in seen_text:
            duplicates += 1
            continue
        if any(jaccard(existing.text, post.text) >= DUPLICATE_TEXT_THRESHOLD for existing in unique):
            duplicates += 1
            continue
        seen_ids.add(identity)
        if url_key:
            seen_urls.add(url_key)
        seen_text.add(fingerprint)
        unique.append(post)
    return unique, duplicates


def mark_repeated_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = [normalize_text(post.get("text")) for post in posts]
    counts = Counter(normalized)
    for post, key in zip(posts, normalized, strict=True):
        similar = sum(1 for other in normalized if other != key and jaccard(key, other) >= 0.8)
        repeated = counts[key] > 1 or similar > 0
        post["repeated"] = repeated
        if repeated:
            post["reliability_score"] = score_post_reliability(
                post["platform"],
                promotional=post["promotional"],
                rumour=post["rumour_language"],
                repeated=True,
            )
    return posts


def sentiment_percentages(posts: list[dict[str, Any]]) -> dict[str, float | None]:
    if not posts:
        return {"positive": None, "negative": None, "neutral": None, "sample_size": 0}
    total = len(posts)
    counts = Counter(post.get("sentiment") or "neutral" for post in posts)
    return {
        "positive": round(100.0 * counts.get("positive", 0) / total, 2),
        "negative": round(100.0 * counts.get("negative", 0) / total, 2),
        "neutral": round(100.0 * counts.get("neutral", 0) / total, 2),
        "sample_size": total,
    }


def detect_abnormal_volume(posts: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    last_24h = 0
    last_7d = 0
    dated = 0
    for post in posts:
        published = post.get("published_at")
        if not published:
            continue
        try:
            stamp = datetime.fromisoformat(published)
        except ValueError:
            continue
        age = hours_ago(stamp, now)
        if age is None or age < 0:
            continue
        dated += 1
        if age <= 24 * 7:
            last_7d += 1
        if age <= 24:
            last_24h += 1
    daily_average = round(last_7d / 7, 2) if last_7d else 0.0
    threshold = max(5.0, 2.0 * daily_average) if last_7d else None
    abnormal = bool(threshold is not None and last_24h >= threshold and last_24h > daily_average)
    return {
        "last_24h": last_24h,
        "last_7d": last_7d,
        "daily_average_7d": daily_average,
        "threshold": threshold,
        "abnormal": abnormal,
        "sample_with_timestamps": dated,
        "status": "ok" if dated else "insufficient_data",
    }


def score_post_reliability(platform: str, *, promotional: bool, rumour: bool, repeated: bool) -> int:
    score = PLATFORM_RELIABILITY.get(platform, 30)
    if promotional:
        score -= 25
    if repeated:
        score -= 15
    if rumour:
        score -= 10
    return max(10, min(100, score))


def source_reliability(source_status: dict[str, Any], posts: list[dict[str, Any]]) -> dict[str, Any]:
    by_platform: dict[str, Any] = {}
    for platform, meta in source_status.items():
        platform_posts = [post for post in posts if post["platform"] == platform]
        if meta.get("status") not in {"ok", "partial"}:
            by_platform[platform] = {
                "score": None,
                "status": meta.get("status"),
                "reason": meta.get("error") or "source unavailable",
            }
            continue
        if not platform_posts:
            by_platform[platform] = {
                "score": PLATFORM_RELIABILITY.get(platform, 30),
                "status": meta.get("status"),
                "reason": "source reachable; no matching public posts collected",
            }
            continue
        average = round(sum(post["reliability_score"] for post in platform_posts) / len(platform_posts), 2)
        by_platform[platform] = {"score": average, "status": meta.get("status"), "posts": len(platform_posts)}
    scored = [entry["score"] for entry in by_platform.values() if isinstance(entry.get("score"), (int, float))]
    overall = round(sum(scored) / len(scored), 2) if scored else None
    return {"overall": overall, "platforms": by_platform}


async def _apply_ollama_sentiment(
    ollama: OllamaService,
    posts: list[dict[str, Any]],
    llm_status: str,
) -> tuple[list[dict[str, Any]], str]:
    payload_items = [
        {"id": index, "text": post["text"][:500]}
        for index, post in enumerate(posts[:25])
    ]
    prompt = (
        "Classify each public discussion post as positive, negative, or neutral toward the stock. "
        "These posts are unverified opinions. Return JSON only: "
        "{\"items\": [{\"id\": 0, \"label\": \"neutral\", \"confidence\": 0.5}]}. "
        "Use only the provided text.\n"
        f"{payload_items}"
    )
    result = await interpret_with_ollama(ollama, prompt)
    if result["status"] != "ok" or not isinstance(result["data"], dict):
        return posts, result["status"]
    labels = {item.get("id"): item for item in result["data"].get("items", []) if isinstance(item, dict)}
    for index, post in enumerate(posts[:25]):
        interpreted = labels.get(index)
        if not interpreted:
            continue
        label = str(interpreted.get("label") or "").lower()
        if label in {"positive", "negative", "neutral"}:
            post["sentiment"] = label
            post["sentiment_method"] = "ollama"
            confidence = interpreted.get("confidence")
            if isinstance(confidence, (int, float)):
                post["sentiment_confidence"] = max(0.0, min(1.0, float(confidence)))
    return posts, llm_status
