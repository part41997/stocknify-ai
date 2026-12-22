"""Company-name queries should resolve to exchange tickers before prediction."""

import pytest

from app.providers.exceptions import ProviderNotFoundError
from app.providers.types import StockInfo, StockSearchHit
from app.services.prediction_service import PredictionService
from tests.fakes import FakeProvider


class ResolveProvider(FakeProvider):
    def get_stock_info(self, symbol: str, exchange: str = "NSE") -> StockInfo:
        if symbol.upper() != "VIKRAMSOLR":
            raise ProviderNotFoundError(f"Quote not found for symbol: {symbol}")
        return StockInfo(
            symbol="VIKRAMSOLR",
            exchange=exchange,
            name="Vikram Solar Limited",
            provider_symbol="VIKRAMSOLR.NS",
        )

    def search_stock(self, query: str, exchange: str | None = None) -> list[StockSearchHit]:
        _ = (query, exchange)
        return [
            StockSearchHit(
                symbol="VIKRAMSOLR",
                exchange="NSE",
                name="Vikram Solar Limited",
                provider_symbol="VIKRAMSOLR.NS",
            )
        ]


@pytest.mark.asyncio
async def test_company_name_resolves_to_exchange_symbol() -> None:
    service = PredictionService(session=None, provider=ResolveProvider())
    resolved = await service._resolve_listing("vikram solar", "NSE")
    assert resolved["status"] == "ok"
    assert resolved["symbol"] == "VIKRAMSOLR"


@pytest.mark.asyncio
async def test_unknown_name_is_rejected_with_symbol_hint() -> None:
    provider = ResolveProvider()
    provider.search_stock = lambda query, exchange=None: []  # type: ignore[method-assign]
    service = PredictionService(session=None, provider=provider)
    resolved = await service._resolve_listing("not a real company", "NSE")
    assert resolved["status"] == "rejected"
    assert resolved["reason"] == "unresolved_symbol"
    assert "exchange symbol" in resolved["detail"]
