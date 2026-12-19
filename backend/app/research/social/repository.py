"""Persist collected social posts, sentiment rows, and research reports."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ops import DataSourceLog
from app.models.research import ResearchReport
from app.models.sentiment import SentimentAnalysis
from app.models.social import SocialPost
from app.models.stock import Stock

UTC = timezone.utc


class SocialRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_stock(self, symbol: str, exchange: str, name: str | None = None) -> Stock:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is not None:
            if name and stock.name == stock.symbol:
                stock.name = name
            return stock
        stock = Stock(symbol=symbol.upper(), exchange=exchange.upper(), name=name or symbol.upper())
        self.session.add(stock)
        await self.session.flush()
        return stock

    async def lookup_company_name(self, symbol: str, exchange: str) -> str | None:
        result = await self.session.execute(
            select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper())
        )
        stock = result.scalar_one_or_none()
        if stock is None or stock.name == stock.symbol:
            return None
        return stock.name

    async def save_research(self, stock_id: UUID, report: dict) -> int:
        written = 0
        now = datetime.now(tz=UTC)
        for post in report.get("posts") or []:
            row = await self._upsert_post(stock_id, post)
            written += 1
            self.session.add(
                SentimentAnalysis(
                    stock_id=stock_id,
                    source_type="social",
                    social_post_id=row.id,
                    score=_sentiment_score(post.get("sentiment")),
                    label=post.get("sentiment"),
                    confidence=_decimal_or_none(post.get("sentiment_confidence")),
                    analyzed_at=now,
                    details={
                        "platform": post.get("platform"),
                        "url": post.get("url"),
                        "reliability_score": post.get("reliability_score"),
                        "promotional": post.get("promotional"),
                        "repeated": post.get("repeated"),
                        "unverified": True,
                        "method": post.get("sentiment_method"),
                    },
                )
            )
        percentages = report.get("sentiment_percentages") or {}
        if percentages.get("sample_size"):
            self.session.add(
                SentimentAnalysis(
                    stock_id=stock_id,
                    source_type="aggregate",
                    score=_aggregate_score(percentages),
                    label=_aggregate_label(percentages),
                    confidence=None,
                    analyzed_at=now,
                    details={
                        "percentages": percentages,
                        "abnormal_volume": report.get("abnormal_volume"),
                        "source_reliability": report.get("source_reliability"),
                        "claims_verified": False,
                    },
                )
            )
        self.session.add(
            ResearchReport(
                stock_id=stock_id,
                title=f"{report.get('symbol')} social sentiment",
                report_type="social_sentiment",
                summary=report.get("disclaimer"),
                content=report,
                llm_model=None if report.get("llm_status") != "ok" else "ollama",
                generated_at=now,
            )
        )
        await self.session.flush()
        return written

    async def log_collection(
        self,
        *,
        source_name: str,
        status: str,
        stock_id: UUID | None,
        fetched: int,
        written: int,
        error_message: str | None = None,
        meta: dict | None = None,
    ) -> None:
        now = datetime.now(tz=UTC)
        self.session.add(
            DataSourceLog(
                source_name=source_name[:64],
                operation="social_sentiment",
                status=status[:16],
                stock_id=stock_id,
                records_fetched=fetched,
                records_written=written,
                started_at=now,
                finished_at=now,
                error_message=error_message,
                request_meta=meta,
            )
        )
        await self.session.flush()

    async def _upsert_post(self, stock_id: UUID, post: dict) -> SocialPost:
        result = await self.session.execute(
            select(SocialPost).where(
                SocialPost.platform == post["platform"],
                SocialPost.external_id == post["external_id"],
            )
        )
        row = result.scalar_one_or_none()
        posted_at = _parse_dt(post.get("published_at")) or datetime.now(tz=UTC)
        payload = {
            "reliability_score": post.get("reliability_score"),
            "sentiment": post.get("sentiment"),
            "promotional": post.get("promotional"),
            "repeated": post.get("repeated"),
            "unverified": True,
        }
        if row is None:
            row = SocialPost(
                stock_id=stock_id,
                platform=post["platform"][:64],
                external_id=str(post["external_id"])[:128],
                author=(post.get("author") or None),
                url=(post.get("url") or None),
                content=post.get("text") or "",
                posted_at=posted_at,
                engagement=post.get("engagement"),
                raw_payload=payload,
            )
            self.session.add(row)
            await self.session.flush()
            return row
        row.stock_id = stock_id
        row.author = post.get("author")
        row.url = post.get("url")
        row.content = post.get("text") or row.content
        row.posted_at = posted_at
        row.engagement = post.get("engagement")
        row.raw_payload = payload
        await self.session.flush()
        return row


def _sentiment_score(label: str | None) -> Decimal:
    if label == "positive":
        return Decimal("1.0000")
    if label == "negative":
        return Decimal("-1.0000")
    return Decimal("0.0000")


def _aggregate_score(percentages: dict) -> Decimal:
    positive = float(percentages.get("positive") or 0)
    negative = float(percentages.get("negative") or 0)
    return Decimal(str(round((positive - negative) / 100.0, 4)))


def _aggregate_label(percentages: dict) -> str:
    positive = float(percentages.get("positive") or 0)
    negative = float(percentages.get("negative") or 0)
    if positive > negative and positive >= 40:
        return "positive"
    if negative > positive and negative >= 40:
        return "negative"
    return "neutral"


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(float(value), 5)))


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed
