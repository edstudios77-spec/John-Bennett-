"""Error envelope, request IDs, security headers and the OpenAPI contract."""

API = "/api/v1"


def test_validation_error_envelope(client, trader):
    r = client.get(f"{API}/market/candles", params={"symbol": "EURUSD", "timeframe": "H7", "count": 0}, headers=trader)
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "VALIDATION_FAILED"
    fields = {tuple(d["location"]) for d in body["error"]["details"]}
    assert ("query", "timeframe") in fields and ("query", "count") in fields
    assert body["request_id"] == r.headers["X-Request-ID"]


def test_malformed_json_body(client):
    r = client.post(f"{API}/auth/login", content="{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_FAILED"


def test_unknown_route_uses_envelope(client):
    r = client.get(f"{API}/does-not-exist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_request_id_echoed_or_generated(client):
    assert client.get(f"{API}/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    assert len(client.get(f"{API}/health").headers["X-Request-ID"]) >= 16
    # Junk request IDs are replaced, not reflected into logs and headers.
    assert client.get(f"{API}/health", headers={"X-Request-ID": "x" * 500}).headers["X-Request-ID"] != "x" * 500


def test_security_headers(client):
    h = client.get(f"{API}/health").headers
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in h


def test_unhandled_errors_do_not_leak(app, client, trader, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internals")
    monkeypatch.setattr(app.state.services.market, "symbols", boom)
    from fastapi.testclient import TestClient
    r = TestClient(app, raise_server_exceptions=False).get(f"{API}/market/symbols", headers=trader)
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internals" not in r.text


def test_openapi_documents_every_route(client):
    spec = client.get(f"{API}/openapi.json").json()
    paths = spec["paths"]
    expected = [
        "/auth/register", "/auth/login", "/auth/refresh", "/auth/logout", "/auth/logout-all", "/auth/me", "/auth/change-password",
        "/users", "/users/me", "/users/{user_id}", "/dashboard/summary", "/settings/me", "/settings/system",
        "/mt5/status", "/mt5/connect", "/mt5/disconnect", "/market/symbols", "/market/quotes", "/market/candles",
        "/account", "/account/positions", "/account/orders", "/trades/history", "/analytics/performance",
        "/strategies", "/strategies/{strategy_id}", "/strategies/{strategy_id}/activation", "/signals", "/orders",
        "/positions/{ticket}/close", "/risk/profile", "/risk/position-size", "/risk/emergency-stop",
        "/risk/emergency-stop/engage", "/risk/emergency-stop/release", "/notifications", "/analysis/{symbol}", "/audit",
    ]
    missing = [p for p in expected if f"{API}{p}" not in paths]
    assert not missing, missing
    for path, ops in paths.items():
        for method, op in ops.items():
            assert op.get("summary"), f"{method.upper()} {path} has no summary"
            assert any(code.startswith("2") for code in op["responses"]), f"{method.upper()} {path} has no success response"
    assert "HTTPBearer" in spec["components"]["securitySchemes"]
    assert client.get(f"{API}/docs").status_code == 200
