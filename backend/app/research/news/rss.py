"""Google News RSS client. Returns source status instead of invented articles."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlencode
from xml.etree import ElementTree

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.research.text import parse_rss_datetime, strip_html

logger = get_logger(__name__)

RSS_HEADERS = {
    "User-Agent": "StocknifyAI/0.1 (personal research; local use)",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


@dataclass
class NewsItem:
    title: str
    description: str
    publisher: str | None
    url: str
    published_at: datetime | None
    query: str
    window: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class NewsFetchResult:
    source: str
    status: str
    items: list[NewsItem] = field(default_factory=list)
    error: str | None = None
    queries: list[str] = field(default_factory=list)


class NewsRssClient(Protocol):
    async def fetch(self, query: str, window: str) -> NewsFetchResult:
        ...


class GoogleNewsRssClient:
    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def fetch(self, query: str, window: str) -> NewsFetchResult:
        params = {
            "q": query,
            "hl": "en-IN",
            "gl": "IN",
            "ceid": "IN:en",
        }
        url = f"{self.settings.google_news_rss_url}?{urlencode(params)}"
        try:
            xml_text = await self._get_text(url)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            status = "access_denied" if code in {401, 403} else "unavailable"
            logger.warning("google_news_rss_http_error", status_code=code, query=query)
            return NewsFetchResult(
                source="google_news_rss",
                status=status,
                error=f"HTTP {code}",
                queries=[query],
            )
        except httpx.HTTPError as exc:
            logger.warning("google_news_rss_unavailable", error=str(exc), query=query)
            return NewsFetchResult(
                source="google_news_rss",
                status="unavailable",
                error=str(exc),
                queries=[query],
            )

        try:
            items = parse_google_news_rss(xml_text, query=query, window=window)
        except ElementTree.ParseError as exc:
            return NewsFetchResult(
                source="google_news_rss",
                status="unavailable",
                error=f"RSS parse error: {exc}",
                queries=[query],
            )
        return NewsFetchResult(source="google_news_rss", status="ok", items=items, queries=[query])

    async def _get_text(self, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(3):
            await asyncio.sleep(self.settings.news_rate_limit_seconds * (attempt + 1))
            try:
                status_code, text, request, response = await self._send(url)
                if status_code == 429 and attempt < 2:
                    last_error = httpx.HTTPStatusError("HTTP 429", request=request, response=response)
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                if status_code >= 400:
                    raise httpx.HTTPStatusError(
                        f"HTTP {status_code}",
                        request=request,
                        response=response,
                    )
                return text
            except httpx.HTTPStatusError:
                raise
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt == 2:
                    raise
                await asyncio.sleep(1.0 * (attempt + 1))
        if last_error:
            raise last_error
        raise httpx.HTTPError("Google News RSS request failed")

    async def _send(self, url: str) -> tuple[int, str, httpx.Request, httpx.Response]:
        if self._client is not None:
            response = await self._client.get(url, headers=RSS_HEADERS)
            return response.status_code, response.text, response.request, response
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(url, headers=RSS_HEADERS)
            return response.status_code, response.text, response.request, response


def parse_google_news_rss(xml_text: str, *, query: str, window: str) -> list[NewsItem]:
    root = ElementTree.fromstring(xml_text)
    items: list[NewsItem] = []
    for node in root.findall("./channel/item"):
        title = (node.findtext("title") or "").strip()
        url = (node.findtext("link") or "").strip()
        if not title or not url:
            continue
        source_node = node.find("source")
        publisher = None
        if source_node is not None and (source_node.text or "").strip():
            publisher = source_node.text.strip()
        elif " - " in title:
            publisher = title.rsplit(" - ", 1)[-1].strip() or None
        description = strip_html(node.findtext("description"))
        published_at = parse_rss_datetime(node.findtext("pubDate"))
        items.append(
            NewsItem(
                title=title,
                description=description,
                publisher=publisher,
                url=url,
                published_at=published_at,
                query=query,
                window=window,
                raw={
                    "guid": node.findtext("guid"),
                    "source_url": source_node.attrib.get("url") if source_node is not None else None,
                },
            )
        )
    return items


def build_news_queries(symbol: str, company_name: str | None, window: str) -> list[str]:
    suffix = "when:1d" if window == "24h" else "when:7d"
    ticker = symbol.upper()
    name = (company_name or "").strip()
    if name and name.upper() != ticker:
        return [f'({ticker} OR "{name}") {suffix}']
    return [f"{ticker} {suffix}"]
