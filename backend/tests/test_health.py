from datetime import datetime

from backend import __version__
from backend.core.config import Settings
from backend.main import create_app
from fastapi.testclient import TestClient


def test_health_returns_ok(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert body["environment"] == "development"
    datetime.fromisoformat(body["server_time_utc"])


def test_live_trading_disabled_by_default(client):
    assert client.get("/api/v1/health").json()["live_trading_enabled"] is False


def test_cors_allows_configured_frontend_origin(client):
    response = client.get(
        "/api/v1/health", headers={"Origin": "http://localhost:5500"}
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5500"


def test_cors_rejects_unknown_origin(client):
    response = client.get("/api/v1/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_openapi_docs_available(client):
    assert client.get("/api/v1/openapi.json").status_code == 200
    assert client.get("/api/v1/docs").status_code == 200


def test_custom_prefix_is_respected():
    from backend.tests.conftest import make_settings
    client = TestClient(create_app(make_settings(api_prefix="api/v2/")))
    assert client.get("/api/v2/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 404
