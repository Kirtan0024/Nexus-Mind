"""Tests for backend health and static entry routes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.version import APP_NAME, APP_VERSION


def test_health_endpoint_returns_ok_without_exposing_secrets(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "ok"
    assert data["app"] == APP_NAME
    assert data["version"] == APP_VERSION
    assert data["database"] == "connected"
    assert data["ai_configured"] is True
    assert "ai_api_key" not in data
    assert "test-key-not-real" not in response.text


def test_frontend_index_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "NexusMind" in response.text


def test_security_headers_are_present(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_normalize_database_url_converts_cloud_postgres_schemes() -> None:
    from backend.database import normalize_database_url

    assert (
        normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("sqlite:///./data/nexusmind.db")
        == "sqlite:///./data/nexusmind.db"
    )
