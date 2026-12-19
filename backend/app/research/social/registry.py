"""Build the configured social platform providers."""

from app.core.config import Settings, get_settings
from app.research.social.base import SocialPlatformProvider
from app.research.social.public_rss import PublicDiscussionRssProvider
from app.research.social.reddit import RedditProvider
from app.research.social.x import XProvider


def get_social_providers(settings: Settings | None = None) -> list[SocialPlatformProvider]:
    config = settings or get_settings()
    names = [item.strip().lower() for item in config.social_providers.split(",") if item.strip()]
    providers: list[SocialPlatformProvider] = []
    for name in names:
        if name == "reddit":
            providers.append(RedditProvider(config))
        elif name in {"x", "twitter"}:
            providers.append(XProvider(config.x_bearer_token))
        elif name in {"public_rss", "rss"}:
            providers.append(PublicDiscussionRssProvider(config))
    if not providers:
        providers.append(RedditProvider(config))
    return providers
