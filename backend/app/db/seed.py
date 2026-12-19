"""Idempotent seed data for local development and tests."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import get_logger
from app.db.session import create_sync_engine
from app.models import (
    CompanyFundamental,
    DataSourceLog,
    FinancialResult,
    IntradayPrice,
    ModelMetric,
    ModelVersion,
    NewsArticle,
    Prediction,
    PredictionFeature,
    PredictionOutcome,
    ResearchReport,
    ScheduledJob,
    SentimentAnalysis,
    ShareholdingPattern,
    SocialPost,
    Stock,
    StockPrice,
    TechnicalIndicator,
    Watchlist,
    WatchlistItem,
)

logger = get_logger(__name__)

STOCK_RELIANCE = uuid.UUID("11111111-1111-4111-8111-111111111111")
STOCK_TCS = uuid.UUID("22222222-2222-4222-8222-222222222222")
STOCK_INFY = uuid.UUID("33333333-3333-4333-8333-333333333333")
MODEL_INTRADAY = uuid.UUID("44444444-4444-4444-8444-444444444444")
MODEL_SWING = uuid.UUID("55555555-5555-4555-8555-555555555555")
NEWS_RELIANCE = uuid.UUID("66666666-6666-4666-8666-666666666666")
SOCIAL_RELIANCE = uuid.UUID("77777777-7777-4777-8777-777777777777")
PREDICTION_INTRADAY = uuid.UUID("88888888-8888-4888-8888-888888888888")
PREDICTION_SWING = uuid.UUID("99999999-9999-4999-8999-999999999999")
WATCHLIST_CORE = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

UTC = timezone.utc


def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=create_sync_engine(), expire_on_commit=False)


def seed_database() -> None:
    """Insert deterministic test rows if they are not already present."""

    SessionLocal = _session_factory()
    with SessionLocal() as session:
        if session.get(Stock, STOCK_RELIANCE) is not None:
            logger.info("seed_skipped", reason="already_present")
            return

        stocks = [
            Stock(
                id=STOCK_RELIANCE,
                symbol="RELIANCE",
                exchange="NSE",
                name="Reliance Industries Ltd",
                isin="INE002A01018",
                sector="Energy",
                industry="Oil & Gas",
                face_value=Decimal("10.0000"),
                listed_on=date(1995, 11, 29),
            ),
            Stock(
                id=STOCK_TCS,
                symbol="TCS",
                exchange="NSE",
                name="Tata Consultancy Services Ltd",
                isin="INE467B01029",
                sector="Information Technology",
                industry="IT Services",
                face_value=Decimal("1.0000"),
                listed_on=date(2004, 8, 25),
            ),
            Stock(
                id=STOCK_INFY,
                symbol="INFY",
                exchange="NSE",
                name="Infosys Ltd",
                isin="INE009A01021",
                sector="Information Technology",
                industry="IT Services",
                face_value=Decimal("5.0000"),
                listed_on=date(1995, 2, 8),
            ),
        ]
        session.add_all(stocks)
        session.flush()

        base_day = datetime(2026, 12, 15, 3, 45, tzinfo=UTC)
        daily_closes = [Decimal("1275.50"), Decimal("1282.10"), Decimal("1278.40")]
        for offset, close in enumerate(daily_closes):
            ts = base_day + timedelta(days=offset)
            session.add(
                StockPrice(
                    stock_id=STOCK_RELIANCE,
                    interval="1d",
                    trade_date=ts.date(),
                    timestamp=ts,
                    open=close - Decimal("4.00"),
                    high=close + Decimal("6.00"),
                    low=close - Decimal("7.50"),
                    close=close,
                    adjusted_close=close,
                    volume=8_500_000 + offset * 100_000,
                    provider="seed",
                    source_timestamp=ts,
                    retrieved_at=ts,
                    quality_status="complete",
                )
            )

        session.add_all(
            [
                IntradayPrice(
                    stock_id=STOCK_RELIANCE,
                    interval="5m",
                    trade_date=date(2026, 12, 17),
                    timestamp=datetime(2026, 12, 17, 3, 45, tzinfo=UTC),
                    open=Decimal("1278.00"),
                    high=Decimal("1279.20"),
                    low=Decimal("1277.40"),
                    close=Decimal("1278.80"),
                    volume=125_000,
                    provider="seed",
                    source_timestamp=datetime(2026, 12, 17, 3, 45, tzinfo=UTC),
                    retrieved_at=datetime(2026, 12, 17, 3, 45, tzinfo=UTC),
                    quality_status="complete",
                ),
                IntradayPrice(
                    stock_id=STOCK_RELIANCE,
                    interval="5m",
                    trade_date=date(2026, 12, 17),
                    timestamp=datetime(2026, 12, 17, 3, 50, tzinfo=UTC),
                    open=Decimal("1278.80"),
                    high=Decimal("1280.10"),
                    low=Decimal("1278.50"),
                    close=Decimal("1279.60"),
                    volume=118_400,
                    provider="seed",
                    source_timestamp=datetime(2026, 12, 17, 3, 50, tzinfo=UTC),
                    retrieved_at=datetime(2026, 12, 17, 3, 50, tzinfo=UTC),
                    quality_status="complete",
                ),
            ]
        )

        session.add_all(
            [
                FinancialResult(
                    stock_id=STOCK_RELIANCE,
                    period_end=date(2026, 9, 30),
                    period_type="quarterly",
                    fiscal_year=2027,
                    fiscal_quarter=2,
                    statement_type="standalone",
                    version=1,
                    is_latest=False,
                    revenue=Decimal("128450.00"),
                    operating_profit=Decimal("22110.00"),
                    net_income=Decimal("16420.00"),
                    eps=Decimal("24.3100"),
                    source="seed",
                ),
                FinancialResult(
                    stock_id=STOCK_RELIANCE,
                    period_end=date(2026, 9, 30),
                    period_type="quarterly",
                    fiscal_year=2027,
                    fiscal_quarter=2,
                    statement_type="standalone",
                    version=2,
                    is_latest=True,
                    revenue=Decimal("128900.00"),
                    operating_profit=Decimal("22240.00"),
                    net_income=Decimal("16510.00"),
                    eps=Decimal("24.4500"),
                    source="seed",
                ),
                FinancialResult(
                    stock_id=STOCK_RELIANCE,
                    period_end=date(2026, 9, 30),
                    period_type="quarterly",
                    fiscal_year=2027,
                    fiscal_quarter=2,
                    statement_type="consolidated",
                    version=1,
                    is_latest=True,
                    revenue=Decimal("235600.00"),
                    operating_profit=Decimal("41200.00"),
                    net_income=Decimal("19340.00"),
                    eps=Decimal("28.6200"),
                    source="seed",
                ),
            ]
        )

        session.add(
            CompanyFundamental(
                stock_id=STOCK_RELIANCE,
                as_of_date=date(2026, 12, 17),
                statement_type="consolidated",
                market_cap=Decimal("1725000.00"),
                pe_ratio=Decimal("24.1500"),
                pb_ratio=Decimal("2.1800"),
                roe=Decimal("0.0920"),
                extras={"source": "seed"},
            )
        )
        session.add(
            ShareholdingPattern(
                stock_id=STOCK_RELIANCE,
                as_of_date=date(2026, 9, 30),
                promoter_pct=Decimal("50.3100"),
                fii_pct=Decimal("22.1400"),
                dii_pct=Decimal("16.8700"),
                public_pct=Decimal("10.6800"),
                details={"source": "seed"},
            )
        )

        news = NewsArticle(
            id=NEWS_RELIANCE,
            stock_id=STOCK_RELIANCE,
            title="Reliance reports steady refining margins",
            source="Seed Wire",
            url="https://example.com/news/reliance-q2-2026",
            published_at=datetime(2026, 12, 16, 6, 30, tzinfo=UTC),
            summary="Seed article used for local testing.",
        )
        social = SocialPost(
            id=SOCIAL_RELIANCE,
            stock_id=STOCK_RELIANCE,
            platform="public_forum",
            external_id="seed-post-1",
            author="market_observer",
            content="Watching RELIANCE into the weekly expiry.",
            posted_at=datetime(2026, 12, 16, 8, 15, tzinfo=UTC),
            engagement={"likes": 12, "reposts": 2},
        )
        session.add_all([news, social])
        session.flush()

        models = [
            ModelVersion(
                id=MODEL_INTRADAY,
                name="intraday_xgb",
                version="0.1.0",
                horizon="intraday",
                hyperparameters={"max_depth": 4, "n_estimators": 100},
                feature_schema={"fields": ["rsi_14", "return_5m", "sentiment"]},
                trained_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
                is_active=True,
            ),
            ModelVersion(
                id=MODEL_SWING,
                name="swing_xgb",
                version="0.1.0",
                horizon="swing",
                hyperparameters={"max_depth": 5, "n_estimators": 200},
                feature_schema={"fields": ["rsi_14", "sma_20", "pe_ratio"]},
                trained_at=datetime(2026, 12, 14, 12, 30, tzinfo=UTC),
                is_active=True,
            ),
        ]
        session.add_all(models)
        session.flush()

        session.add_all(
            [
                ModelMetric(
                    model_version_id=MODEL_INTRADAY,
                    metric_name="accuracy",
                    metric_value=Decimal("0.61230000"),
                    dataset_split="test",
                    evaluated_at=datetime(2026, 12, 14, 12, 5, tzinfo=UTC),
                ),
                ModelMetric(
                    model_version_id=MODEL_SWING,
                    metric_name="accuracy",
                    metric_value=Decimal("0.58410000"),
                    dataset_split="test",
                    evaluated_at=datetime(2026, 12, 14, 12, 35, tzinfo=UTC),
                ),
            ]
        )

        session.add_all(
            [
                SentimentAnalysis(
                    stock_id=STOCK_RELIANCE,
                    source_type="news",
                    news_article_id=NEWS_RELIANCE,
                    score=Decimal("0.4200"),
                    label="positive",
                    confidence=Decimal("0.81000"),
                    analyzed_at=datetime(2026, 12, 16, 6, 45, tzinfo=UTC),
                ),
                SentimentAnalysis(
                    stock_id=STOCK_RELIANCE,
                    source_type="social",
                    social_post_id=SOCIAL_RELIANCE,
                    score=Decimal("0.1100"),
                    label="neutral",
                    confidence=Decimal("0.64000"),
                    analyzed_at=datetime(2026, 12, 16, 8, 20, tzinfo=UTC),
                ),
            ]
        )

        session.add(
            TechnicalIndicator(
                stock_id=STOCK_RELIANCE,
                interval="1d",
                trade_date=date(2026, 12, 17),
                timestamp=datetime(2026, 12, 17, 3, 45, tzinfo=UTC),
                indicator_name="rsi_14",
                indicator_value=Decimal("54.220000"),
                parameters={"period": 14},
                values={"rsi": 54.22},
            )
        )
        session.add(
            ResearchReport(
                stock_id=STOCK_RELIANCE,
                title="RELIANCE seed research snapshot",
                summary="Deterministic research payload for local testing.",
                content={
                    "thesis": "Integrated energy and retail cash flows remain the core drivers.",
                    "risks": ["crude volatility", "retail competition"],
                },
                llm_model="llama3.2",
                generated_at=datetime(2026, 12, 17, 10, 0, tzinfo=UTC),
            )
        )

        session.add_all(
            [
                Prediction(
                    id=PREDICTION_INTRADAY,
                    stock_id=STOCK_RELIANCE,
                    model_version_id=MODEL_INTRADAY,
                    horizon="intraday",
                    predicted_at=datetime(2026, 12, 17, 4, 0, tzinfo=UTC),
                    target_at=datetime(2026, 12, 17, 10, 0, tzinfo=UTC),
                    direction="up",
                    predicted_return=Decimal("0.004200"),
                    probability_up=Decimal("0.610000"),
                    probability_down=Decimal("0.270000"),
                    probability_flat=Decimal("0.120000"),
                    confidence=Decimal("0.610000"),
                    status="closed",
                ),
                Prediction(
                    id=PREDICTION_SWING,
                    stock_id=STOCK_RELIANCE,
                    model_version_id=MODEL_SWING,
                    horizon="swing",
                    predicted_at=datetime(2026, 12, 17, 10, 5, tzinfo=UTC),
                    target_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
                    direction="up",
                    predicted_return=Decimal("0.018000"),
                    probability_up=Decimal("0.570000"),
                    probability_down=Decimal("0.310000"),
                    probability_flat=Decimal("0.120000"),
                    confidence=Decimal("0.570000"),
                    status="open",
                ),
            ]
        )
        session.flush()

        session.add_all(
            [
                PredictionFeature(
                    prediction_id=PREDICTION_INTRADAY,
                    captured_at=datetime(2026, 12, 17, 4, 0, tzinfo=UTC),
                    feature_snapshot={"rsi_14": 54.22, "return_5m": 0.0011, "sentiment": 0.42},
                ),
                PredictionFeature(
                    prediction_id=PREDICTION_SWING,
                    captured_at=datetime(2026, 12, 17, 10, 5, tzinfo=UTC),
                    feature_snapshot={"rsi_14": 54.22, "sma_20": 1268.4, "pe_ratio": 24.15},
                ),
                PredictionOutcome(
                    prediction_id=PREDICTION_INTRADAY,
                    realized_return=Decimal("0.003100"),
                    realized_direction="up",
                    was_correct=True,
                    evaluated_at=datetime(2026, 12, 17, 10, 5, tzinfo=UTC),
                    details={"source": "seed"},
                ),
            ]
        )

        watchlist = Watchlist(
            id=WATCHLIST_CORE,
            name="Core NSE",
            description="Seed watchlist for local testing.",
        )
        session.add(watchlist)
        session.flush()
        session.add_all(
            [
                WatchlistItem(watchlist_id=WATCHLIST_CORE, stock_id=STOCK_RELIANCE, notes="Energy bellwether"),
                WatchlistItem(watchlist_id=WATCHLIST_CORE, stock_id=STOCK_TCS),
                WatchlistItem(watchlist_id=WATCHLIST_CORE, stock_id=STOCK_INFY),
            ]
        )

        session.add(
            DataSourceLog(
                source_name="seed",
                operation="bootstrap",
                status="success",
                stock_id=STOCK_RELIANCE,
                records_fetched=3,
                records_written=3,
                started_at=datetime(2026, 12, 17, 3, 0, tzinfo=UTC),
                finished_at=datetime(2026, 12, 17, 3, 1, tzinfo=UTC),
                request_meta={"dataset": "testing"},
            )
        )
        session.add_all(
            [
                ScheduledJob(
                    job_key="intraday_poll",
                    name="Intraday price poll",
                    description="Collect cash-session quotes.",
                    interval_seconds=60,
                    timezone="Asia/Kolkata",
                    extra={"seed": True},
                ),
                ScheduledJob(
                    job_key="daily_history",
                    name="Daily history sync",
                    cron_expression="30 16 * * 1-5",
                    timezone="Asia/Kolkata",
                    extra={"seed": True},
                ),
            ]
        )

        session.commit()
        stock_count = session.scalar(select(Stock.id).limit(1))
        logger.info("seed_completed", stocks=3, sample_stock=str(stock_count))


def main() -> None:
    seed_database()


if __name__ == "__main__":
    main()
