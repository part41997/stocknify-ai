"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Stocknify AI API."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Stocknify AI"
    app_env: str = "development"
    app_debug: bool = True
    log_level: str = "INFO"
    log_json: bool = False

    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    backend_cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    api_v1_prefix: str = "/api/v1"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "stocknify"
    postgres_user: str = "stocknify"
    postgres_password: str = "stocknify_dev_password"
    database_url: str = (
        "postgresql+asyncpg://stocknify:stocknify_dev_password@localhost:5432/stocknify"
    )
    database_url_sync: str = (
        "postgresql+psycopg://stocknify:stocknify_dev_password@localhost:5432/stocknify"
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: int = 60

    google_news_rss_url: str = "https://news.google.com/rss/search"
    news_rate_limit_seconds: float = 1.0
    reddit_base_url: str = "https://www.reddit.com"
    reddit_oauth_url: str = "https://oauth.reddit.com"
    reddit_token_url: str = "https://www.reddit.com/api/v1/access_token"
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "StocknifyAI/0.1 (personal research; local use)"
    social_providers: str = "reddit"
    x_bearer_token: str = ""
    discussion_rss_urls: str = ""

    market_data_provider: str = "yahoo"
    market_data_api_key: str = ""
    market_data_rate_limit_seconds: float = 1.0
    market_data_max_retries: int = 3
    market_data_retry_base_seconds: float = 0.5
    market_data_daily_stale_days: int = 4
    market_data_intraday_stale_minutes: int = 20

    nse_base_url: str = "https://www.nseindia.com"
    nse_archives_url: str = "https://nsearchives.nseindia.com"
    bse_base_url: str = "https://www.bseindia.com"
    bse_api_url: str = "https://api.bseindia.com"
    filing_rate_limit_seconds: float = 1.0
    filing_max_retries: int = 3
    filing_retry_base_seconds: float = 0.5
    filing_timeout_seconds: float = 20.0

    scheduler_enabled: bool = True
    scheduler_timezone: str = "Asia/Kolkata"
    intraday_poll_interval_seconds: int = 60

    ml_artifacts_dir: str = "./artifacts"
    intraday_model_name: str = "intraday_xgb"
    swing_model_name: str = "swing_xgb"

    auth_enabled: bool = True
    auth_username: str = "admin"
    auth_password: str = ""
    auth_password_hash: str = ""
    jwt_secret: str = "dev-only-change-me-jwt-secret-32chars"
    jwt_expire_minutes: int = 720
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120
    rate_limit_login_per_minute: int = 8
    redis_url: str = ""

    upload_max_bytes: int = 5_000_000
    trading_enabled: bool = False

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cookie_samesite")
    @classmethod
    def normalize_samesite(cls, value: str) -> str:
        lowered = value.lower()
        if lowered not in {"lax", "strict", "none"}:
            return "lax"
        return lowered

    @field_validator("trading_enabled")
    @classmethod
    def disable_automatic_trading(cls, value: bool) -> bool:
        _ = value
        return False

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() in {"development", "dev", "local"}

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
