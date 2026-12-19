"""Provider interface for public social and discussion sources."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class SocialPostRecord:
    platform: str
    external_id: str
    url: str | None
    text: str
    published_at: datetime | None
    author: str | None = None
    engagement: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class SocialFetchResult:
    platform: str
    status: str
    posts: list[SocialPostRecord] = field(default_factory=list)
    error: str | None = None
    query: str | None = None


class SocialPlatformProvider(ABC):
    """Collect public posts for a stock. Future platforms implement this interface."""

    name: str

    @abstractmethod
    async def search(
        self,
        symbol: str,
        company_name: str | None = None,
    ) -> SocialFetchResult:
        """Return posts or a recorded unavailable/denied status. Never invent posts."""
