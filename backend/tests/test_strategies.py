"""Strategy CRUD, validation and ownership."""

API = "/api/v1"

VALID = {
    "name": "EMA trend",
    "symbol": "EURUSD",
    "timeframe": "H1",
    "config": {
        "indicators": {"ema_fast": 20, "ema_slow": 50},
        "entry_rules": [{"side": "BUY", "left": "EMA_FAST", "op": "crosses_above", "right": "EMA_SLOW"},
                        {"side": "SELL", "left": "EMA_FAST", "op": "crosses_below", "right": "EMA_SLOW"}],
        "stop_loss": {"mode": "atr", "value": 1.5},
        "take_profit": {"mode": "rr", "value": 2},
        "sessions": ["london", "newyork"],
    },
}


def test_crud(client, trader):
    r = client.post(f"{API}/strategies", json=VALID, headers=trader)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["active"] is False and s["name"] == "EMA trend"
    assert client.get(f"{API}/strategies/{s['id']}", headers=trader).status_code == 200
    assert [x["id"] for x in client.get(f"{API}/strategies", headers=trader).json()] == [s["id"]]

    u = client.patch(f"{API}/strategies/{s['id']}", json={"description": "trend follower"}, headers=trader)
    assert u.status_code == 200 and u.json()["description"] == "trend follower"
    a = client.post(f"{API}/strategies/{s['id']}/activation", json={"active": True}, headers=trader)
    assert a.status_code == 200 and a.json()["active"] is True

    assert client.delete(f"{API}/strategies/{s['id']}", headers=trader).status_code == 204
    assert client.get(f"{API}/strategies/{s['id']}", headers=trader).status_code == 404


def test_validation(client, trader):
    bad_ema = {**VALID, "config": {**VALID["config"], "indicators": {"ema_fast": 50, "ema_slow": 20}}}
    assert client.post(f"{API}/strategies", json=bad_ema, headers=trader).status_code == 422
    no_rules = {**VALID, "config": {**VALID["config"], "entry_rules": []}}
    assert client.post(f"{API}/strategies", json=no_rules, headers=trader).status_code == 422
    value_missing = {**VALID, "config": {**VALID["config"], "entry_rules": [{"side": "BUY", "left": "RSI", "op": ">", "right": "VALUE"}]}}
    assert client.post(f"{API}/strategies", json=value_missing, headers=trader).status_code == 422
    assert client.post(f"{API}/strategies", json={**VALID, "symbol": "NOPE"}, headers=trader).status_code in (404, 422)
    assert client.post(f"{API}/strategies", json={**VALID, "timeframe": "H2"}, headers=trader).status_code == 422


def test_duplicate_name_per_owner(client, trader):
    assert client.post(f"{API}/strategies", json=VALID, headers=trader).status_code == 201
    r = client.post(f"{API}/strategies", json={**VALID, "name": "  ema   TREND "}, headers=trader)
    assert r.status_code == 409


def test_other_users_strategies_are_invisible(client, trader, make_user):
    other = make_user("trader")[0]
    sid = client.post(f"{API}/strategies", json=VALID, headers=trader).json()["id"]
    assert client.get(f"{API}/strategies/{sid}", headers=other).status_code == 404
    assert client.patch(f"{API}/strategies/{sid}", json={"description": "x"}, headers=other).status_code == 404
    assert client.delete(f"{API}/strategies/{sid}", headers=other).status_code == 404
    assert client.get(f"{API}/strategies", headers=other).json() == []
    # Same name is fine for a different owner.
    assert client.post(f"{API}/strategies", json=VALID, headers=other).status_code == 201
