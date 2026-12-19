"""Provider-layer errors."""


class ProviderError(Exception):
    """Raised when a market-data provider fails after retries."""


class ProviderNotFoundError(ProviderError):
    """Raised when a symbol or company cannot be resolved."""
