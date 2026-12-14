"""Phase 1 backend API tests."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _make_client() -> TestClient:
    settings = Settings(
        app_name="Personal AI Assistant Test",
        app_env="test",
        app_version="0.1.0",
        cors_origins_raw="http://localhost:5173",
    )
    return TestClient(create_app(settings))


def test_health_endpoint_returns_expected_payload() -> None:
    with _make_client() as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Personal AI Assistant Test"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] == "test"
    assert payload["phase"]
    assert payload["uptime_seconds"] >= 0
    assert payload["checks"]["api"] == "ready"
    assert payload["checks"]["mcp"] == "ready_7_servers"
    assert "timestamp" in payload


def test_cors_allows_configured_origin_and_blocks_unknown_origin() -> None:
    with _make_client() as client:
        allowed = client.get(
            "/api/health",
            headers={"Origin": "http://localhost:5173"},
        )
        disallowed = client.get(
            "/api/health",
            headers={"Origin": "https://evil.example.com"},
        )

    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in disallowed.headers


def test_unknown_route_returns_consistent_error_shape() -> None:
    with _make_client() as client:
        response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "HTTP_404"
    assert "timestamp" in payload
