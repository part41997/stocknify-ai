"""API integration coverage for health, auth-disabled research listing, and trading lock."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def test_research_reports_endpoint_is_reachable() -> None:
    response = client.get("/api/v1/research/reports")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "empty"}
    assert isinstance(payload["items"], list)


def test_automatic_trading_stays_disabled() -> None:
    settings = get_settings()
    assert settings.trading_enabled is False
    root = client.get("/")
    assert root.status_code == 200
    assert "trade" not in root.json()


def test_cors_rejects_unknown_origin() -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") != "https://evil.example"
    assert response.headers.get("access-control-allow-origin") != "*"
