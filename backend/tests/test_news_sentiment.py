"""Tests for news research and social sentiment agents."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.research.lexicon import classify_sentiment, detect_events, is_promotional, is_rumour
from app.research.news.agent import NewsResearchAgent, deduplicate_articles, headline_key, score_relevance
from app.research.news.rss import NewsFetchResult, NewsItem, parse_google_news_rss
from app.research.social.agent import SocialSentimentAgent, detect_abnormal_volume, sentiment_percentages
from app.research.social.base import SocialFetchResult, SocialPlatformProvider, SocialPostRecord
from app.research.social.reddit import RedditProvider, parse_reddit_listing
from app.research.social.x import XProvider
from app.research.text import strip_html
from app.services.ollama_service import OllamaService
from app.core.config import Settings

UTC = timezone.utc
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Reliance reports record profit growth - Economic Times</title>
      <link>https://news.google.com/rss/articles/aaa</link>
      <pubDate>Sat, 19 Dec 2026 08:00:00 GMT</pubDate>
      <description>Quarterly results beat estimates.</description>
      <source url="https://economictimes.indiatimes.com">Economic Times</source>
    </item>
    <item>
      <title>Reliance reports record profit growth - Economic Times</title>
      <link>https://news.google.com/rss/articles/aaa</link>
      <pubDate>Sat, 19 Dec 2026 08:00:00 GMT</pubDate>
      <description>Duplicate headline.</description>
      <source url="https://economictimes.indiatimes.com">Economic Times</source>
    </item>
    <item>
      <title>Rumour: Reliance reportedly in talks to acquire rival - Example Wire</title>
      <link>https://news.google.com/rss/articles/bbb</link>
      <pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate>
      <description>Sources say a deal may happen. Unverified.</description>
      <source url="https://example.com">Example Wire</source>
    </item>
  </channel>
</rss>
"""


class FakeRssClient:
    def __init__(self, results: dict[tuple[str, str], NewsFetchResult] | None = None, default: NewsFetchResult | None = None):
        self.results = results or {}
        self.default = default
        self.calls: list[tuple[str, str]] = []

    async def fetch(self, query: str, window: str) -> NewsFetchResult:
        self.calls.append((query, window))
        if (query, window) in self.results:
            return self.results[(query, window)]
        if self.default is not None:
            return self.default
        items = parse_google_news_rss(SAMPLE_RSS, query=query, window=window)
        return NewsFetchResult(source="google_news_rss", status="ok", items=items, queries=[query])


class FakeSocialProvider(SocialPlatformProvider):
    def __init__(self, name: str, result: SocialFetchResult) -> None:
        self.name = name
        self.result = result

    async def search(self, symbol: str, company_name: str | None = None) -> SocialFetchResult:
        _ = (symbol, company_name)
        return self.result


class UnavailableOllama(OllamaService):
    def __init__(self) -> None:
        super().__init__(Settings())

    async def is_available(self) -> bool:
        return False


def test_parse_google_news_rss_keeps_required_fields() -> None:
    items = parse_google_news_rss(SAMPLE_RSS, query="RELIANCE when:7d", window="7d")
    assert len(items) == 3
    first = items[0]
    assert first.title.startswith("Reliance reports record profit")
    assert first.publisher == "Economic Times"
    assert first.url.endswith("/aaa")
    assert first.published_at == datetime(2026, 12, 19, 8, 0, tzinfo=UTC)
    assert "Quarterly results" in first.description


def test_strip_html_from_rss_description() -> None:
    assert strip_html('<a href="https://example.com">Hello</a>') == "Hello"


def test_deduplicate_articles_by_url_and_title() -> None:
    items = parse_google_news_rss(SAMPLE_RSS, query="RELIANCE when:7d", window="7d")
    unique, duplicates = deduplicate_articles(items)
    assert len(unique) == 2
    assert duplicates == 1


def test_duplicate_headlines_ignore_publisher_suffix() -> None:
    left = NewsItem(
        title="Reliance dissolves China subsidiary - Daily Excelsior",
        description="",
        publisher="Daily Excelsior",
        url="https://news.google.com/rss/articles/one",
        published_at=NOW,
        query="RELIANCE",
        window="7d",
    )
    right = NewsItem(
        title="Reliance dissolves China subsidiary - TradingView",
        description="",
        publisher="TradingView",
        url="https://news.google.com/rss/articles/two",
        published_at=NOW,
        query="RELIANCE",
        window="7d",
    )
    unique, duplicates = deduplicate_articles([left, right])
    assert headline_key(left.title) == headline_key(right.title)
    assert len(unique) == 1
    assert duplicates == 1


def test_sentiment_events_and_rumours() -> None:
    assert classify_sentiment("record profit growth")[0] == "positive"
    assert classify_sentiment("fraud probe and penalty")[0] == "negative"
    assert classify_sentiment("company update")[0] == "neutral"
    assert "earnings" in detect_events("quarterly results and net profit")
    assert is_rumour("reportedly in talks, sources say")
    assert is_promotional("Join telegram for guaranteed return multibagger")


def test_relevance_score_bounds() -> None:
    item = NewsItem(
        title="RELIANCE reports record profit",
        description="Reliance Industries quarterly results",
        publisher="Economic Times",
        url="https://example.com/a",
        published_at=NOW - timedelta(hours=2),
        query="RELIANCE",
        window="24h",
    )
    score = score_relevance(item, "RELIANCE", "Reliance Industries", NOW)
    assert 0 <= score <= 100
    assert score >= 60
    quote = NewsItem(
        title="RELIANCE.NS Stock Price, News, Quote & History",
        description="Reliance Industries quote page",
        publisher="Yahoo Finance",
        url="https://example.com/quote",
        published_at=NOW - timedelta(hours=2),
        query="RELIANCE",
        window="24h",
    )
    quote_score = score_relevance(quote, "RELIANCE", "Reliance Industries", NOW)
    assert quote_score < score


@pytest.mark.asyncio
async def test_news_agent_returns_structured_json_and_original_links() -> None:
    agent = NewsResearchAgent(rss_client=FakeRssClient(), ollama=UnavailableOllama())
    report = await agent.research("RELIANCE", "Reliance Industries", now=NOW)
    assert report["agent"] == "news_research"
    assert report["llm_status"] == "unavailable"
    assert report["counts"]["duplicates_removed"] >= 1
    assert report["articles"]
    assert all(article["url"] for article in report["articles"])
    assert report["windows"]["24h"]
    assert report["windows"]["7d"]
    assert report["rumours"]
    assert report["summary"]
    assert report["source_status"]["google_news_rss"]["status"] == "ok"


@pytest.mark.asyncio
async def test_news_agent_records_unavailable_source_without_inventing_articles() -> None:
    denied = NewsFetchResult(
        source="google_news_rss",
        status="access_denied",
        error="HTTP 403",
        queries=["RELIANCE when:1d"],
    )
    agent = NewsResearchAgent(rss_client=FakeRssClient(default=denied), ollama=UnavailableOllama())
    report = await agent.research("RELIANCE", "Reliance Industries", now=NOW)
    assert report["articles"] == []
    assert report["summary"] is None
    assert report["collection_status"] == "access_denied"
    assert report["source_status"]["google_news_rss"]["status"] == "access_denied"


def test_parse_reddit_listing() -> None:
    payload = {
        "data": {
            "children": [
                {
                    "data": {
                        "id": "abc123",
                        "title": "RELIANCE looking strong",
                        "selftext": "Watching the breakout",
                        "permalink": "/r/IndianStockMarket/comments/abc123/reliance/",
                        "created_utc": NOW.timestamp(),
                        "author": "trader1",
                        "score": 12,
                        "num_comments": 3,
                        "subreddit": "IndianStockMarket",
                    }
                }
            ]
        }
    }
    posts = parse_reddit_listing(payload)
    assert len(posts) == 1
    assert posts[0].platform == "reddit"
    assert posts[0].url.endswith("/reliance/")
    assert "RELIANCE" in posts[0].text


@pytest.mark.asyncio
async def test_reddit_provider_records_access_denied() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, request=request, json={"message": "Forbidden"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = RedditProvider(Settings(), client=client)
        result = await provider.search("RELIANCE", "Reliance Industries")
    assert result.status == "access_denied"
    assert result.posts == []
    assert result.error == "HTTP 403"


@pytest.mark.asyncio
async def test_social_agent_percentages_reliability_and_unverified_claims() -> None:
    posts = [
        SocialPostRecord(
            platform="reddit",
            external_id="1",
            url="https://reddit.com/1",
            text="RELIANCE profit growth looks strong",
            published_at=NOW - timedelta(hours=2),
        ),
        SocialPostRecord(
            platform="reddit",
            external_id="2",
            url="https://reddit.com/2",
            text="RELIANCE fraud probe is a risk",
            published_at=NOW - timedelta(hours=3),
        ),
        SocialPostRecord(
            platform="reddit",
            external_id="3",
            url="https://reddit.com/3",
            text="Join telegram for guaranteed return on RELIANCE",
            published_at=NOW - timedelta(hours=1),
        ),
        SocialPostRecord(
            platform="reddit",
            external_id="1",
            url="https://reddit.com/1",
            text="RELIANCE profit growth looks strong",
            published_at=NOW - timedelta(hours=2),
        ),
    ]
    provider = FakeSocialProvider(
        "reddit",
        SocialFetchResult(platform="reddit", status="ok", posts=posts, query="RELIANCE"),
    )
    agent = SocialSentimentAgent(providers=[provider], ollama=UnavailableOllama())
    report = await agent.analyse("RELIANCE", "Reliance Industries", now=NOW)
    assert report["claims_verified"] is False
    assert "unverified" in report["disclaimer"].lower()
    assert report["counts"]["duplicates_removed"] == 1
    assert report["sentiment_percentages"]["sample_size"] == 3
    assert report["sentiment_percentages"]["positive"] is not None
    assert report["promotional_or_repeated"]
    assert report["source_reliability"]["overall"] is not None
    assert all(post["claim_status"] == "unverified_social_claim" for post in report["posts"])
    assert report["llm_status"] == "unavailable"


@pytest.mark.asyncio
async def test_social_agent_records_denied_source_and_empty_percentages() -> None:
    provider = FakeSocialProvider(
        "reddit",
        SocialFetchResult(platform="reddit", status="access_denied", error="HTTP 403", posts=[]),
    )
    agent = SocialSentimentAgent(providers=[provider, XProvider()], ollama=UnavailableOllama())
    report = await agent.analyse("TCS", "Tata Consultancy Services", now=NOW)
    assert report["posts"] == []
    assert report["sentiment_percentages"]["positive"] is None
    assert report["source_status"]["reddit"]["status"] == "access_denied"
    assert report["source_status"]["x"]["status"] == "not_configured"
    assert report["source_reliability"]["platforms"]["reddit"]["score"] is None


def test_abnormal_volume_and_empty_percentages() -> None:
    assert sentiment_percentages([])["positive"] is None
    posts = []
    for index in range(8):
        posts.append(
            {
                "published_at": (NOW - timedelta(hours=1 + index)).isoformat(),
            }
        )
    for index in range(2):
        posts.append(
            {
                "published_at": (NOW - timedelta(days=3, hours=index)).isoformat(),
            }
        )
    volume = detect_abnormal_volume(posts, NOW)
    assert volume["last_24h"] == 8
    assert volume["abnormal"] is True


def test_social_provider_interface_is_abstract() -> None:
    assert issubclass(RedditProvider, SocialPlatformProvider)
    assert issubclass(XProvider, SocialPlatformProvider)
