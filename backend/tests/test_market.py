"""Market and account data in development mode: generated, and labelled as such."""

API = "/api/v1"


def test_requires_auth(client):
    assert client.get(f"{API}/market/symbols").status_code == 401


def test_symbols(client, viewer):
    r = client.get(f"{API}/market/symbols", headers=viewer)
    assert r.status_code == 200
    names = {s["symbol"] for s in r.json()["items"]}
    assert {"EURUSD", "XAUUSD"} <= names
    assert r.json()["source"] == "MOCK" and r.json()["is_live"] is False
    assert client.get(f"{API}/market/symbols/NOPE", headers=viewer).status_code == 404


def test_quotes_are_labelled_mock(client, viewer):
    r = client.get(f"{API}/market/quotes", params={"symbols": "EURUSD,USDJPY"}, headers=viewer)
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "MOCK" and body["is_live"] is False
    for q in body["items"]:
        assert q["ask"] > q["bid"] > 0
    assert client.get(f"{API}/market/quotes", params={"symbols": "EURUSD,FAKE"}, headers=viewer).status_code == 404


def test_candles(client, viewer):
    r = client.get(f"{API}/market/candles", params={"symbol": "EURUSD", "timeframe": "H1", "count": 200}, headers=viewer)
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "MOCK" and body["is_live"] is False and len(body["candles"]) == 200
    times = [c["time"] for c in body["candles"]]
    assert times == sorted(times) and len(set(times)) == 200
    for c in body["candles"]:
        assert c["low"] <= min(c["open"], c["close"]) <= max(c["open"], c["close"]) <= c["high"]
    assert client.get(f"{API}/market/candles", params={"symbol": "EURUSD", "timeframe": "H1", "count": 100000}, headers=viewer).status_code == 422


def test_account_positions_history_labelled(client, viewer):
    acc = client.get(f"{API}/account", headers=viewer).json()
    assert acc["source"] == "MOCK" and acc["is_live"] is False and acc["equity"] > 0
    pos = client.get(f"{API}/account/positions", headers=viewer).json()
    assert pos["source"] == "MOCK" and pos["is_live"] is False
    hist = client.get(f"{API}/trades/history", params={"limit": 10}, headers=viewer).json()
    assert hist["source"] == "MOCK" and len(hist["items"]) <= 10 and hist["total"] >= len(hist["items"])
    perf = client.get(f"{API}/analytics/performance", headers=viewer).json()
    assert perf["source"] == "MOCK" and 0 <= perf["win_rate"] <= 100


def test_dashboard_summary(client, viewer):
    r = client.get(f"{API}/dashboard/summary", headers=viewer)
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "MOCK" and body["is_live"] is False and body["live_trading_enabled"] is False


def test_health_reports_mode(client):
    body = client.get(f"{API}/health").json()
    assert body["data_mode"] == "mock" and body["live_trading_enabled"] is False
