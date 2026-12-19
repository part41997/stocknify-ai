"""Placeholder X provider. Collection stays disabled until an official API is configured."""

from app.research.social.base import SocialFetchResult, SocialPlatformProvider


class XProvider(SocialPlatformProvider):
    name = "x"

    def __init__(self, bearer_token: str = "") -> None:
        self.bearer_token = bearer_token

    async def search(self, symbol: str, company_name: str | None = None) -> SocialFetchResult:
        _ = (symbol, company_name)
        if not self.bearer_token:
            return SocialFetchResult(
                platform=self.name,
                status="not_configured",
                error="X API credentials are not configured",
            )
        return SocialFetchResult(
            platform=self.name,
            status="unavailable",
            error="X collection is not implemented yet. Add an official API client to this provider.",
        )
