"""Risk profile, position sizing, emergency stop, and refused order execution."""

API = "/api/v1"

ORDER = {"client_order_id": "test-order-0001", "symbol": "EURUSD", "side": "BUY", "volume": 0.1,
         "stop_loss": 1.0, "take_profit": 2.0}


def test_default_and_saved_risk_profile(client, trader):
    p = client.get(f"{API}/risk/profile", headers=trader).json()
    assert p["require_stop_loss"] is True and p["risk_per_trade_percent"] <= 2
    p["risk_per_trade_percent"] = 0.5
    r = client.put(f"{API}/risk/profile", json=p, headers=trader)
    assert r.status_code == 200 and r.json()["risk_per_trade_percent"] == 0.5
    assert client.get(f"{API}/risk/profile", headers=trader).json()["risk_per_trade_percent"] == 0.5


def test_risk_profile_validation(client, trader):
    p = client.get(f"{API}/risk/profile", headers=trader).json()
    assert client.put(f"{API}/risk/profile", json={**p, "risk_per_trade_percent": 25}, headers=trader).status_code == 422
    # Symbol exposure larger than total exposure makes no sense.
    assert client.put(f"{API}/risk/profile", json={**p, "max_exposure_per_symbol_percent": 80,
                                                     "max_aggregate_exposure_percent": 40}, headers=trader).status_code == 422


def test_position_size(client, viewer):
    r = client.post(f"{API}/risk/position-size", json={"symbol": "EURUSD", "risk_percent": 1, "stop_loss_points": 200,
                                                        "equity": 10000}, headers=viewer)
    assert r.status_code == 200, r.text
    body = r.json()
    # 1% of 10,000 = 100; EURUSD loses 1 per point per lot → 200 points = 200 per lot → 0.5 lots.
    assert body["risk_amount"] == 100 and body["lots"] == 0.5 and body["actual_risk"] <= 100


def test_position_size_rounds_down_and_warns(client, viewer):
    r = client.post(f"{API}/risk/position-size", json={"symbol": "EURUSD", "risk_percent": 0.01, "stop_loss_points": 5000,
                                                        "equity": 1000}, headers=viewer).json()
    assert r["lots"] == 0 and r["warnings"]


def test_orders_are_validated_then_refused(client, trader):
    r = client.post(f"{API}/orders", json={**ORDER, "volume": -1}, headers=trader)
    assert r.status_code == 422
    r = client.post(f"{API}/orders", json={**ORDER, "stop_loss": 2.0, "take_profit": 1.0}, headers=trader)
    assert r.status_code == 422  # BUY with stop above take-profit
    r = client.post(f"{API}/orders", json={**ORDER, "order_type": "LIMIT"}, headers=trader)
    assert r.status_code == 422  # LIMIT needs a price

    r = client.post(f"{API}/orders", json=ORDER, headers=trader)
    assert r.status_code == 403 and r.json()["error"]["code"] == "TRADING_DISABLED"
    for method, path, body in [("post", "/positions/1/close", None), ("patch", "/positions/1", {"stop_loss": 1.0}),
                               ("delete", "/orders/pending/1", None)]:
        resp = client.request(method.upper(), f"{API}{path}", json=body, headers=trader)
        assert resp.status_code == 403 and resp.json()["error"]["code"] == "TRADING_DISABLED", path


def test_viewer_cannot_submit_orders(client, viewer):
    assert client.post(f"{API}/orders", json=ORDER, headers=viewer).status_code == 403


def test_refused_orders_are_audited(client, admin, trader):
    client.post(f"{API}/orders", json=ORDER, headers=trader)
    items = client.get(f"{API}/audit", params={"action": "order."}, headers=admin).json()["items"]
    assert any(i["outcome"] == "denied" and i["details"].get("reason") == "execution not available" for i in items)


def test_emergency_stop(client, admin, trader):
    assert client.get(f"{API}/risk/emergency-stop", headers=trader).json()["active"] is False
    assert client.post(f"{API}/risk/emergency-stop/engage", json={"reason": "test"}, headers=trader).status_code == 200
    state = client.get(f"{API}/risk/emergency-stop", headers=trader).json()
    assert state["active"] is True and state["reason"] == "test"

    r = client.post(f"{API}/orders", json=ORDER, headers=trader)
    assert r.status_code == 403 and r.json()["error"]["code"] == "EMERGENCY_STOP_ACTIVE"
    # Everyone hears about it.
    notes = client.get(f"{API}/notifications", params={"category": "risk"}, headers=admin).json()["items"]
    assert notes

    # Releasing needs an admin and an explicit acknowledgement.
    assert client.post(f"{API}/risk/emergency-stop/release", json={"acknowledge": True}, headers=trader).status_code == 403
    assert client.post(f"{API}/risk/emergency-stop/release", json={"acknowledge": False}, headers=admin).status_code == 422
    r = client.post(f"{API}/risk/emergency-stop/release", json={"acknowledge": True}, headers=admin)
    assert r.status_code == 200 and r.json()["active"] is False


def test_mt5_and_later_phase_features_say_so(client, admin):
    st = client.get(f"{API}/mt5/status", headers=admin).json()
    assert st["connected"] is False and st["connector"] == "none"
    r = client.post(f"{API}/mt5/connect", json={"login": 123, "server": "Demo-Server", "password": "hunter2"}, headers=admin)
    assert r.status_code == 501 and r.json()["error"]["code"] == "FEATURE_NOT_AVAILABLE"
    assert "hunter2" not in client.get(f"{API}/audit", headers=admin).text
    assert client.get(f"{API}/analysis/EURUSD", headers=admin).status_code == 501
    assert client.post(f"{API}/analysis/EURUSD/ai", headers=admin).status_code == 501
