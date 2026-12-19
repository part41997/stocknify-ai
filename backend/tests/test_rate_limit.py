"""Login rate limiting."""

import pytest
from fastapi.testclient import TestClient

from app.core.auth import reset_runtime_password_hash
from app.core.config import get_settings
from app.core.rate_limit import _memory
from app.main import app


@pytest.fixture
def limited_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "3")
    monkeypatch.setenv("AUTH_PASSWORD", "test-password-ok")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-stocknify-ai-32")
    get_settings.cache_clear()
    reset_runtime_password_hash()
    _memory._hits.clear()
    with TestClient(app) as client:
        yield client
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    reset_runtime_password_hash()
    _memory._hits.clear()


def test_login_is_rate_limited(limited_client: TestClient) -> None:
    statuses = []
    for _ in range(5):
        response = limited_client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong-password"},
        )
        statuses.append(response.status_code)
    assert 429 in statuses
    limited = limited_client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
