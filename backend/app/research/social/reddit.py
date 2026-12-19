"""Reddit public discussion provider.

Uses official OAuth when client credentials are configured. Otherwise it tries
Reddit's public JSON search. Access denial is recorded; posts are never fabricated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.research.social.base import SocialFetchResult, SocialPlatformProvider, SocialPostRecord
from app.research.text import strip_html

logger = get_logger(__name__)
UTC = timezone.utc


class RedditProvider(SocialPlatformProvider):
    name = "reddit"

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def search(self, symbol: str, company_name: str | None = None) -> SocialFetchResult:
        query = _build_query(symbol, company_name)
        headers = {"User-Agent": self.settings.reddit_user_agent, "Accept": "application/json"}
        try:
            if self.settings.reddit_client_id and self.settings.reddit_client_secret:
                payload = await self._oauth_search(query, headers)
            else:
                payload = await self._public_search(query, headers)
        except httpx.HTTPStatusError as exc:
            status = "access_denied" if exc.response.status_code in {401, 403} else "unavailable"
            logger.warning("reddit_http_error", status_code=exc.response.status_code, query=query)
            return SocialFetchResult(
                platform=self.name,
                status=status,
                error=f"HTTP {exc.response.status_code}",
                query=query,
            )
        except httpx.HTTPError as exc:
            logger.warning("reddit_unavailable", error=str(exc), query=query)
            return SocialFetchResult(platform=self.name, status="unavailable", error=str(exc), query=query)
        except ValueError as exc:
            return SocialFetchResult(platform=self.name, status="unavailable", error=str(exc), query=query)

        posts = parse_reddit_listing(payload)
        return SocialFetchResult(platform=self.name, status="ok", posts=posts, query=query)

    async def _public_search(self, query: str, headers: dict[str, str]) -> dict[str, Any]:
        url = f"{self.settings.reddit_base_url.rstrip('/')}/search.json"
        params = {"q": query, "sort": "new", "t": "week", "limit": 50, "type": "link"}
        return await self._get_json(url, headers=headers, params=params)

    async def _oauth_search(self, query: str, headers: dict[str, str]) -> dict[str, Any]:
        token = await self._access_token(headers)
        oauth_headers = {**headers, "Authorization": f"Bearer {token}"}
        url = f"{self.settings.reddit_oauth_url.rstrip('/')}/search"
        params = {"q": query, "sort": "new", "t": "week", "limit": 50, "type": "link"}
        return await self._get_json(url, headers=oauth_headers, params=params)

    async def _access_token(self, headers: dict[str, str]) -> str:
        auth = (self.settings.reddit_client_id, self.settings.reddit_client_secret)
        data = {"grant_type": "client_credentials"}
        payload = await self._post_json(self.settings.reddit_token_url, headers=headers, data=data, auth=auth)
        token = payload.get("access_token")
        if not token:
            raise ValueError("Reddit OAuth token response did not include access_token")
        return str(token)

    async def _get_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        response = await self._request("GET", url, headers=headers, params=params)
        return _json_object(response)

    async def _post_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        data: dict[str, str],
        auth: tuple[str, str],
    ) -> dict[str, Any]:
        response = await self._request("POST", url, headers=headers, data=data, auth=auth)
        return _json_object(response)

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        if self._client is not None:
            response = await self._client.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.request(method, url, **kwargs)
            response.raise_for_status()
            return response


def parse_reddit_listing(payload: dict[str, Any]) -> list[SocialPostRecord]:
    children = (((payload or {}).get("data") or {}).get("children")) or []
    posts: list[SocialPostRecord] = []
    for child in children:
        data = child.get("data") if isinstance(child, dict) else None
        if not isinstance(data, dict):
            continue
        external_id = str(data.get("id") or "").strip()
        title = strip_html(data.get("title"))
        body = strip_html(data.get("selftext"))
        text = " ".join(part for part in (title, body) if part).strip()
        if not external_id or not text:
            continue
        created = data.get("created_utc")
        published_at = None
        if isinstance(created, (int, float)):
            published_at = datetime.fromtimestamp(created, tz=UTC)
        permalink = data.get("permalink")
        url = f"https://www.reddit.com{permalink}" if permalink else data.get("url")
        posts.append(
            SocialPostRecord(
                platform="reddit",
                external_id=external_id,
                url=url,
                text=text,
                published_at=published_at,
                author=data.get("author"),
                engagement={
                    "score": data.get("score"),
                    "num_comments": data.get("num_comments"),
                    "upvote_ratio": data.get("upvote_ratio"),
                },
                raw={"subreddit": data.get("subreddit"), "over_18": data.get("over_18")},
            )
        )
    return posts


def _build_query(symbol: str, company_name: str | None) -> str:
    parts = [symbol.upper()]
    name = (company_name or "").strip()
    if name and name.upper() != symbol.upper():
        parts.append(f'"{name}"')
    return " OR ".join(parts)


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise ValueError("Reddit response was not JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("Reddit response was not a JSON object")
    return payload
