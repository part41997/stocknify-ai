"""Persist collected news articles, sentiment rows, and research reports."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.news import NewsArticle
from app.models.ops import DataSourceLog
from app.models.research import ResearchReport
from app.models.sentiment import SentimentAnalysis
from app.models.stock import Stock

UTC = timezone.utc


class NewsRepository:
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
        for article in report.get("articles") or []:
            row = await self._upsert_article(stock_id, article)
            written += 1
            self.session.add(
                SentimentAnalysis(
                    stock_id=stock_id,
                    source_type="news",
                    news_article_id=row.id,
                    score=_sentiment_score(article.get("sentiment")),
                    label=article.get("sentiment"),
                    confidence=_decimal_or_none(article.get("sentiment_confidence")),
                    analyzed_at=now,
                    details={
                        "relevance": article.get("relevance"),
                        "events": article.get("events"),
                        "unverified": article.get("unverified"),
                        "method": article.get("sentiment_method"),
                        "url": article.get("url"),
                    },
                )
            )
        self.session.add(
            ResearchReport(
                stock_id=stock_id,
                title=f"{report.get('symbol')} news research",
                report_type="news",
                summary=report.get("summary"),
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
                source_name="google_news_rss",
                operation="news_research",
                status=status,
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

    async def _upsert_article(self, stock_id: UUID, article: dict) -> NewsArticle:
        result = await self.session.execute(select(NewsArticle).where(NewsArticle.url == article["url"]))
        row = result.scalar_one_or_none()
        published_at = _parse_dt(article.get("published_at"))
        payload = {
            "title": article["title"][:512],
            "description": article.get("description"),
            "publisher": article.get("publisher"),
            "relevance": article.get("relevance"),
            "sentiment": article.get("sentiment"),
            "events": article.get("events"),
            "unverified": article.get("unverified"),
            "article_url": article.get("article_url"),
        }
        if row is None:
            row = NewsArticle(
                stock_id=stock_id,
                title=article["title"][:512],
                source=(article.get("publisher") or None),
                url=article["url"][:1024],
                published_at=published_at,
                summary=article.get("description"),
                content=article.get("description"),
                raw_payload=payload,
            )
            self.session.add(row)
            await self.session.flush()
            return row
        row.stock_id = stock_id
        row.title = article["title"][:512]
        row.source = article.get("publisher")
        row.published_at = published_at
        row.summary = article.get("description")
        row.content = article.get("description")
        row.raw_payload = payload
        await self.session.flush()
        return row


def _sentiment_score(label: str | None) -> Decimal:
    if label == "positive":
        return Decimal("1.0000")
    if label == "negative":
        return Decimal("-1.0000")
    return Decimal("0.0000")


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
