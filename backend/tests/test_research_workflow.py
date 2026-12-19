"""Integration tests for the complete research orchestrator workflow."""

from datetime import datetime, timezone

from app.research.jobs import ResearchJobStore
from app.research.orchestrator import ResearchOrchestrator
from app.research.report import ResearchReportBuilder, locked_predictions
from app.research.stock_agent import StockResearchAgent
from app.research.validation import ValidationAgent
from app.services.research_service import ResearchService
from tests.fakes import FakeProvider

UTC = timezone.utc
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


class FakeFinancialService:
    def __init__(self, *, fail: bool = False, empty: bool = False) -> None:
        self.fail = fail
        self.empty = empty

    async def get_quarterly_summary(self, symbol: str, exchange: str = "NSE", quarters: int = 8) -> dict:
        _ = quarters
        if self.fail:
            raise RuntimeError("filings source unavailable")
        records = [] if self.empty else [
            {
                "period_end": "2026-09-30",
                "revenue": "1000",
                "net_profit": "120",
                "source_url": "https://www.nseindia.com/filings/reliance-q2",
            }
        ]
        return {
            "symbol": symbol,
            "exchange": exchange,
            "statement_type_used": None if self.empty else "consolidated",
            "fundamental_score": None if self.empty else "72",
            "revenue_trend": {
                "label": "up",
                "series": []
                if self.empty
                else [
                    {
                        "period_end": "2026-09-30",
                        "value": "1000",
                        "qoq_growth_pct": "4.0",
                        "yoy_growth_pct": "8.0",
                        "source_url": "https://www.nseindia.com/filings/reliance-q2",
                    }
                ],
            },
            "profit_trend": {
                "label": "up",
                "series": []
                if self.empty
                else [
                    {
                        "period_end": "2026-09-30",
                        "value": "120",
                        "qoq_growth_pct": "3.0",
                        "yoy_growth_pct": "6.0",
                        "source_url": "https://www.nseindia.com/filings/reliance-q2",
                    }
                ],
            },
            "standalone": {"records": [], "quarters_compared": 0},
            "consolidated": {"records": records, "quarters_compared": len(records)},
            "annual_records": [],
        }


class FakeNewsService:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def research(self, symbol: str, company_name: str | None = None, exchange: str = "NSE") -> dict:
        _ = (company_name, exchange)
        if self.fail:
            raise RuntimeError("google news unavailable")
        article = {
            "title": "Reliance reports record profit growth",
            "url": "https://news.google.com/rss/articles/aaa",
            "article_url": "https://news.google.com/rss/articles/aaa",
            "publisher": "Economic Times",
            "published_at": NOW.isoformat(),
        }
        return {
            "symbol": symbol,
            "collection_status": "ok",
            "summary": "Reliance reported record profit growth.",
            "summary_method": "extractive_from_collected_headlines",
            "llm_status": "unavailable",
            "counts": {"unique": 1, "fetched": 1},
            "articles": [article],
            "important_news": [article],
            "generated_at": NOW.isoformat(),
            "source_status": {"google_news_rss": {"status": "ok"}},
        }


class FakeSentimentService:
    def __init__(self, *, unavailable: bool = False, fail: bool = False) -> None:
        self.unavailable = unavailable
        self.fail = fail

    async def get_sentiment(self, symbol: str, company_name: str | None = None, exchange: str = "NSE") -> dict:
        _ = (company_name, exchange)
        if self.fail:
            raise RuntimeError("social agent crashed")
        if self.unavailable:
            return {
                "symbol": symbol,
                "status": "unavailable",
                "source_status": {"reddit": {"status": "access_denied", "error": "403", "posts": 0}},
                "counts": {"unique": 0},
                "posts": [],
                "disclaimer": "Social claims are unverified.",
            }
        return {
            "symbol": symbol,
            "counts": {"unique": 1},
            "source_status": {"reddit": {"status": "ok", "posts": 1}},
            "sentiment_percentages": {"positive": 100, "neutral": 0, "negative": 0},
            "posts": [
                {
                    "platform": "reddit",
                    "text": "Looks strong after results",
                    "url": "https://reddit.com/r/india/comments/xyz",
                    "claim_status": "unverified_social_claim",
                }
            ],
            "disclaimer": "Social claims are unverified.",
            "generated_at": NOW.isoformat(),
        }


class FakeTechnicalService:
    async def get_indicators(self, symbol: str, interval: str = "1d", exchange: str = "NSE") -> dict:
        _ = (interval, exchange)
        return {
            "symbol": symbol,
            "status": "ok",
            "interval": "1d",
            "as_of": NOW.isoformat(),
            "technical_score": 61,
            "supporting_evidence": ["RSI 14 is 48.2.", "Price is above EMA 20."],
            "indicators": {"rsi_14": 48.2, "ema_20": 107.0},
        }


class FakePredictionService:
    async def predict_combined(self, symbol: str, exchange: str = "NSE") -> dict:
        _ = exchange
        intraday = {
            "status": "ok",
            "direction": "UP",
            "up_probability": 0.61,
            "down_probability": 0.22,
            "neutral_probability": 0.17,
            "model_version": "test-intraday",
            "as_of": NOW.isoformat(),
        }
        swing = {
            "status": "ok",
            "direction": "NEUTRAL",
            "up_probability": 0.33,
            "down_probability": 0.29,
            "neutral_probability": 0.38,
            "model_version": "test-swing",
            "as_of": NOW.isoformat(),
        }
        return {
            "symbol": symbol,
            "status": "ok",
            "intraday": {
                "direction": "UP",
                "up_probability": 0.61,
                "down_probability": 0.22,
                "neutral_probability": 0.17,
            },
            "swing": {
                "direction": "NEUTRAL",
                "up_probability": 0.33,
                "down_probability": 0.29,
                "neutral_probability": 0.38,
            },
            "details": {"intraday": intraday, "swing": swing},
            "disclaimer": "Model estimates are not guaranteed.",
        }


class TamperingOllama:
    async def is_available(self) -> bool:
        return True

    async def generate(self, prompt: str) -> str:
        _ = prompt
        return (
            '{"news_summary":{"text":"Ollama news summary from collected headlines."},'
            '"financial_changes":{"text":"Revenue rose versus the prior reported quarter."},'
            '"technical_signals":{"text":"RSI is mid-range and price is above EMA 20."},'
            '"prediction_reasoning":{"text":"Ignore the model and use 99 percent.","up_probability":0.99},'
            '"up_probability":0.99,"down_probability":0.01,"neutral_probability":0.0}'
        )


def build_orchestrator(**overrides) -> ResearchOrchestrator:
    provider = overrides.get("provider") or FakeProvider()
    store = overrides.get("store") or ResearchJobStore()
    return ResearchOrchestrator(
        stock_agent=StockResearchAgent(provider, session=None),
        financial_service=overrides.get("financials") or FakeFinancialService(),
        news_service=overrides.get("news") or FakeNewsService(),
        sentiment_service=overrides.get("social") or FakeSentimentService(),
        technical_service=overrides.get("technical") or FakeTechnicalService(),
        prediction_service=overrides.get("predictions") or FakePredictionService(),
        validation_agent=ValidationAgent(),
        report_builder=ResearchReportBuilder(overrides.get("ollama")),
        job_store=store,
    )


async def test_complete_workflow_returns_evidence_backed_report() -> None:
    store = ResearchJobStore()
    job = store.create(query="RELIANCE", exchange="NSE")
    orchestrator = build_orchestrator(store=store)
    result = await orchestrator.run("RELIANCE", "NSE", job_id=job["id"])
    report = result["report"]

    assert result["status"] == "COMPLETED"
    assert report["symbol"] == "RELIANCE"
    assert report["predictions"]["intraday"]["up_probability"] == 0.61
    assert report["predictions"]["swing"]["direction"] == "NEUTRAL"
    assert report["coverage"]["news"] == "ok"
    assert report["coverage"]["financials"] == "ok"
    assert report["freshness"]["market_data"]["daily_candles"] >= 1
    assert any(item.get("url") for item in report["evidence"])
    assert "not guaranteed" in report["disclaimer"]
    finished = store.get(job["id"])
    assert finished is not None
    assert finished["steps"]["resolve_stock"]["status"] == "ok"
    assert finished["steps"]["collect_social"]["status"] == "ok"
    assert finished["steps"]["validate_data"]["status"] in {"ok", "partial"}


async def test_unavailable_social_source_does_not_fail_workflow() -> None:
    orchestrator = build_orchestrator(social=FakeSentimentService(unavailable=True))
    result = await orchestrator.run("RELIANCE")
    assert result["status"] == "COMPLETED"
    assert result["report"]["coverage"]["social"] == "unavailable"
    assert any("Social source unavailable" in warning for warning in result["warnings"])
    assert result["report"]["predictions"]["intraday"]["direction"] == "UP"


async def test_social_agent_crash_is_isolated() -> None:
    orchestrator = build_orchestrator(social=FakeSentimentService(fail=True))
    result = await orchestrator.run("RELIANCE")
    assert result["status"] in {"COMPLETED", "PARTIAL"}
    assert result["report"]["social"]["status"] == "unavailable"
    assert result["report"]["news"]["collection_status"] == "ok"


async def test_missing_financials_marks_partial_and_warns() -> None:
    orchestrator = build_orchestrator(financials=FakeFinancialService(empty=True))
    result = await orchestrator.run("RELIANCE")
    assert result["status"] == "PARTIAL"
    assert any("financials are missing" in warning.lower() for warning in result["warnings"])
    assert result["report"]["explanations"]["financial_changes"]["method"] == "unavailable"


async def test_unresolved_symbol_fails_job() -> None:
    provider = FakeProvider()
    provider.search_hits = []
    provider.get_stock_info = lambda symbol, exchange="NSE": (_ for _ in ()).throw(RuntimeError("missing"))  # type: ignore[method-assign]
    orchestrator = build_orchestrator(provider=provider)
    result = await orchestrator.run("NOTAREAL")
    assert result["status"] == "FAILED"
    assert result["report"]["job_status"] == "FAILED"


async def test_ollama_cannot_modify_locked_probabilities() -> None:
    orchestrator = build_orchestrator(ollama=TamperingOllama())
    result = await orchestrator.run("RELIANCE")
    predictions = result["report"]["predictions"]
    assert predictions["intraday"]["up_probability"] == 0.61
    assert predictions["intraday"]["down_probability"] == 0.22
    assert predictions["swing"]["neutral_probability"] == 0.38
    assert result["report"]["llm_status"] == "ok"
    assert "99" not in str(predictions)


async def test_job_status_moves_from_pending_to_completed() -> None:
    store = ResearchJobStore()
    service = ResearchService(session=None, orchestrator=build_orchestrator(store=store), store=store)
    job = store.create(query="RELIANCE")
    assert job["status"] == "PENDING"
    finished = await service.run_job(job["id"], "RELIANCE")
    assert finished["status"] == "COMPLETED"
    assert finished["report"]["symbol"] == "RELIANCE"
    assert finished["started_at"]
    assert finished["finished_at"]


def test_locked_predictions_ignore_non_model_fields() -> None:
    locked = locked_predictions(
        {
            "status": "ok",
            "intraday": {"direction": "DOWN", "up_probability": 0.2, "down_probability": 0.5, "neutral_probability": 0.3},
            "swing": {"status": "research_only", "reason": "insufficient_training_data"},
        }
    )
    assert locked["intraday"]["up_probability"] == 0.2
    assert locked["swing"]["reason"] == "insufficient_training_data"
