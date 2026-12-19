"""Authentication, password hashing, and protected API checks."""

import pytest
from fastapi.testclient import TestClient

from app.core.auth import reset_runtime_password_hash
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.main import app


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_USERNAME", "admin")
    monkeypatch.setenv("AUTH_PASSWORD", "test-password-ok")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-stocknify-ai-32")
    get_settings.cache_clear()
    reset_runtime_password_hash()
    with TestClient(app) as client:
        yield client
    monkeypatch.setenv("AUTH_ENABLED", "false")
    get_settings.cache_clear()
    reset_runtime_password_hash()


def test_password_hash_is_not_plaintext() -> None:
    hashed = hash_password("test-password-ok")
    assert hashed != "test-password-ok"
    assert hashed.startswith("$2")
    assert verify_password("test-password-ok", hashed)
    assert verify_password("wrong-password", hashed) is False


def test_health_stays_public(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/health")
    assert response.status_code == 200


def test_dashboard_requires_authentication(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/dashboard")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_login_sets_session_and_unlocks_api(auth_client: TestClient) -> None:
    denied = auth_client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "invalid_credentials"

    login = auth_client.post("/api/v1/auth/login", json={"username": "admin", "password": "test-password-ok"})
    assert login.status_code == 200
    payload = login.json()
    assert payload["username"] == "admin"
    assert payload["access_token"]
    assert "stocknify_session" in login.cookies

    me = auth_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "admin"

    watchlist = auth_client.get("/api/v1/watchlist")
    assert watchlist.status_code == 200


def test_bearer_token_unlocks_protected_route(auth_client: TestClient) -> None:
    login = auth_client.post("/api/v1/auth/login", json={"username": "admin", "password": "test-password-ok"})
    token = login.json()["access_token"]
    auth_client.cookies.clear()
    response = auth_client.get("/api/v1/scheduler", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


def test_login_validation_rejects_empty_password(auth_client: TestClient) -> None:
    response = auth_client.post("/api/v1/auth/login", json={"username": "admin", "password": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
