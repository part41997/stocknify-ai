"""Coordinate independent research agents into one evidence-backed report."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from app.core.logging import get_logger
from app.research.jobs import ResearchJobStore
from app.research.report import ResearchReportBuilder, locked_predictions
from app.research.stock_agent import StockResearchAgent
from app.research.validation import ValidationAgent

logger = get_logger(__name__)

StepFn = Callable[[], Awaitable[dict[str, Any]]]


class ResearchOrchestrator:
    def __init__(
        self,
        *,
        stock_agent: StockResearchAgent,
        financial_service: Any,
        news_service: Any,
        sentiment_service: Any,
        technical_service: Any,
        prediction_service: Any,
        validation_agent: ValidationAgent | None = None,
        report_builder: ResearchReportBuilder | None = None,
        job_store: ResearchJobStore | None = None,
    ) -> None:
        self.stock_agent = stock_agent
        self.financial_service = financial_service
        self.news_service = news_service
        self.sentiment_service = sentiment_service
        self.technical_service = technical_service
        self.prediction_service = prediction_service
        self.validation_agent = validation_agent or ValidationAgent()
        self.report_builder = report_builder or ResearchReportBuilder()
        self.job_store = job_store

    async def run(self, query: str, exchange: str = "NSE", *, job_id: str | None = None) -> dict[str, Any]:
        if job_id and self.job_store is not None:
            self.job_store.mark_running(job_id, "resolve_stock")

        bundle: dict[str, Any] = {"query": query, "exchange": exchange.upper()}
        resolved = await self._step(job_id, "resolve_stock", lambda: self.stock_agent.resolve(query, exchange))
        bundle["stock"] = resolved
        if resolved.get("status") != "ok":
            return self._fail(job_id, bundle, resolved.get("detail") or "Unable to resolve stock symbol")

        symbol = str(resolved["symbol"])
        exchange = str(resolved.get("exchange") or exchange).upper()
        bundle["symbol"] = symbol
        bundle["exchange"] = exchange
        name = resolved.get("name")

        existing = await self._step(job_id, "check_existing_data", lambda: self.stock_agent.check_existing(symbol, exchange))
        market = await self._step(
            job_id,
            "fetch_missing_data",
            lambda: self.stock_agent.fetch_missing(symbol, exchange, existing),
        )
        market = {**existing, **market}
        if market.get("latest_daily_at") is None:
            market["latest_daily_at"] = existing.get("latest_daily_at")
        if not market.get("daily_candles"):
            market["daily_candles"] = existing.get("daily_candles") or 0
        if market.get("status") == "ok" and market.get("daily_candles"):
            market["missing_daily"] = False
        bundle["market"] = market

        bundle["financials"] = await self._step(
            job_id,
            "collect_financials",
            lambda: self.financial_service.get_quarterly_summary(symbol, exchange=exchange),
        )
        bundle["news"] = await self._step(
            job_id,
            "collect_news",
            lambda: self.news_service.research(symbol, company_name=name, exchange=exchange),
        )
        social = await self._step(
            job_id,
            "collect_social",
            lambda: self.sentiment_service.get_sentiment(symbol, company_name=name, exchange=exchange),
        )
        sources = social.get("source_status") or {}
        if sources and all(
            (meta or {}).get("status") in {"unavailable", "access_denied", "not_configured"}
            for meta in sources.values()
        ):
            social["status"] = "unavailable"
            if job_id and self.job_store is not None:
                self.job_store.record_step(job_id, "collect_social", _step_payload(social))
        bundle["social"] = social
        bundle["technical"] = await self._step(
            job_id,
            "calculate_technicals",
            lambda: self.technical_service.get_indicators(symbol, interval="1d", exchange=exchange),
        )

        predictions = await self._step(
            job_id,
            "generate_predictions",
            lambda: self.prediction_service.predict_combined(symbol, exchange),
        )
        bundle["predictions"] = predictions
        if job_id and self.job_store is not None:
            self.job_store.record_step(
                job_id,
                "generate_intraday_prediction",
                _step_payload(predictions.get("details", {}).get("intraday") or predictions.get("intraday") or predictions),
            )
            self.job_store.record_step(
                job_id,
                "generate_swing_prediction",
                _step_payload(predictions.get("details", {}).get("swing") or predictions.get("swing") or predictions),
            )

        bundle["llm_status"] = (bundle.get("news") or {}).get("llm_status") or "unavailable"
        validation = self.validation_agent.validate(bundle)
        bundle["validation"] = validation
        if job_id and self.job_store is not None:
            self.job_store.record_step(job_id, "validate_data", _step_payload(validation))

        report = await self.report_builder.build(bundle)
        report["predictions"] = locked_predictions(predictions)
        report["job_id"] = job_id
        if job_id and self.job_store is not None:
            self.job_store.record_step(job_id, "create_report", {"status": "ok"})

        status = _final_status(validation, market)
        report["job_status"] = status
        return {
            "status": status,
            "symbol": symbol,
            "exchange": exchange,
            "warnings": validation.get("warnings") or [],
            "coverage": validation.get("coverage"),
            "freshness": validation.get("freshness"),
            "report": report,
            "bundle": bundle,
        }

    async def _step(self, job_id: str | None, step: str, factory: StepFn) -> dict[str, Any]:
        if job_id and self.job_store is not None:
            self.job_store.mark_running(job_id, step)
        try:
            result = await factory()
            if not isinstance(result, dict):
                result = {"status": "failed", "detail": "Agent returned a non-object payload"}
        except Exception as exc:  # noqa: BLE001
            logger.warning("research_agent_failed", step=step, error=str(exc))
            result = {"status": "unavailable", "detail": str(exc), "error": str(exc)}
        if job_id and self.job_store is not None:
            self.job_store.record_step(job_id, step, _step_payload(result))
        return result

    def _fail(self, job_id: str | None, bundle: dict[str, Any], detail: str) -> dict[str, Any]:
        report = {
            "symbol": bundle.get("symbol"),
            "exchange": bundle.get("exchange"),
            "job_status": "FAILED",
            "warnings": [detail],
            "coverage": {"stock": "failed"},
            "disclaimer": "Research stopped because the stock symbol could not be resolved.",
        }
        return {
            "status": "FAILED",
            "symbol": bundle.get("symbol"),
            "exchange": bundle.get("exchange"),
            "warnings": [detail],
            "coverage": {"stock": "failed"},
            "freshness": {},
            "report": report,
            "bundle": bundle,
            "error_message": detail,
        }


def _step_payload(result: dict[str, Any]) -> dict[str, Any]:
    status = result.get("status") or result.get("collection_status") or "ok"
    if status in {"ok", "partial", "research_only", "rejected", "unavailable", "failed", "missing"}:
        mapped = status
    elif result.get("direction"):
        mapped = "ok"
    else:
        mapped = "ok" if not result.get("error") else "unavailable"
    return {
        "status": mapped,
        "detail": result.get("detail") or result.get("reason") or result.get("error"),
    }


def _final_status(validation: dict[str, Any], market: dict[str, Any]) -> str:
    if validation.get("critical_missing") or int(market.get("daily_candles") or 0) == 0:
        return "FAILED" if int(market.get("daily_candles") or 0) == 0 else "PARTIAL"
    if validation.get("status") == "ok":
        return "COMPLETED"
    return "PARTIAL"
