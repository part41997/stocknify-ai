"""Schema metadata checks that do not require a running database."""

from app.db.base import Base, import_models

import_models()


EXPECTED_TABLES = {
    "stocks",
    "stock_prices",
    "intraday_prices",
    "financial_results",
    "company_fundamentals",
    "shareholding_patterns",
    "news_articles",
    "social_posts",
    "sentiment_analysis",
    "technical_indicators",
    "research_jobs",
    "research_reports",
    "predictions",
    "prediction_features",
    "prediction_outcomes",
    "model_versions",
    "model_metrics",
    "app_users",
    "watchlists",
    "watchlist_items",
    "data_source_logs",
    "scheduled_jobs",
}


def test_expected_tables_are_registered() -> None:
    assert EXPECTED_TABLES <= set(Base.metadata.tables)


def test_candle_tables_use_bigint_primary_keys() -> None:
    for table_name in ("stock_prices", "intraday_prices"):
        column = Base.metadata.tables[table_name].c.id
        assert column.primary_key
        assert str(column.type).lower() == "bigint"


def test_main_entities_use_uuid_primary_keys() -> None:
    for table_name in ("stocks", "predictions", "news_articles", "watchlists"):
        column = Base.metadata.tables[table_name].c.id
        assert "uuid" in str(column.type).lower()


def test_duplicate_guards_exist() -> None:
    prices = Base.metadata.tables["stock_prices"]
    intraday = Base.metadata.tables["intraday_prices"]
    news = Base.metadata.tables["news_articles"]
    assert any(constraint.name == "uq_stock_prices_candle" for constraint in prices.constraints)
    assert any(constraint.name == "uq_intraday_prices_candle" for constraint in intraday.constraints)
    assert any(constraint.name == "uq_news_articles_url" for constraint in news.constraints)
