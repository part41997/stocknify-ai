"""Optional permitted public discussion RSS feeds."""

from __future__ import annotations

from xml.etree import ElementTree

import httpx

from app.core.config import Settings, get_settings
from app.research.social.base import SocialFetchResult, SocialPlatformProvider, SocialPostRecord
from app.research.text import parse_rss_datetime, strip_html, text_fingerprint


class PublicDiscussionRssProvider(SocialPlatformProvider):
    name = "public_rss"

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def search(self, symbol: str, company_name: str | None = None) -> SocialFetchResult:
        urls = [item.strip() for item in self.settings.discussion_rss_urls.split(",") if item.strip()]
        if not urls:
            return SocialFetchResult(
                platform=self.name,
                status="not_configured",
                error="No permitted discussion RSS URLs are configured",
            )
        query_terms = {symbol.upper()}
        if company_name:
            query_terms.add(company_name.lower())
        posts: list[SocialPostRecord] = []
        errors: list[str] = []
        denied = False
        for url in urls:
            try:
                xml_text = await self._get_text(url)
                posts.extend(_parse_discussion_rss(xml_text, url, query_terms))
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {401, 403}:
                    denied = True
                errors.append(f"{url}: HTTP {exc.response.status_code}")
            except (httpx.HTTPError, ElementTree.ParseError) as exc:
                errors.append(f"{url}: {exc}")
        if posts:
            status = "partial" if errors else "ok"
            return SocialFetchResult(platform=self.name, status=status, posts=posts, error="; ".join(errors) or None)
        if denied:
            return SocialFetchResult(platform=self.name, status="access_denied", error="; ".join(errors))
        return SocialFetchResult(
            platform=self.name,
            status="unavailable" if errors else "ok",
            error="; ".join(errors) or None,
        )

    async def _get_text(self, url: str) -> str:
        headers = {"User-Agent": "StocknifyAI/0.1 (personal research; local use)"}
        if self._client is not None:
            response = await self._client.get(url, headers=headers)
            response.raise_for_status()
            return response.text
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.text


def _parse_discussion_rss(xml_text: str, feed_url: str, query_terms: set[str]) -> list[SocialPostRecord]:
    root = ElementTree.fromstring(xml_text)
    posts: list[SocialPostRecord] = []
    for node in root.findall("./channel/item"):
        title = strip_html(node.findtext("title"))
        description = strip_html(node.findtext("description"))
        text = " ".join(part for part in (title, description) if part).strip()
        haystack = text.lower()
        if not text or not any(term.lower() in haystack for term in query_terms):
            continue
        link = (node.findtext("link") or "").strip() or None
        guid = (node.findtext("guid") or link or text_fingerprint(text))[:128]
        posts.append(
            SocialPostRecord(
                platform="public_rss",
                external_id=guid,
                url=link,
                text=text,
                published_at=parse_rss_datetime(node.findtext("pubDate")),
                raw={"feed_url": feed_url},
            )
        )
    return posts
