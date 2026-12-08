"""Notifications, signals and per-user settings."""

from datetime import datetime, timezone

import pytest

from backend.core.errors import ConflictError
from backend.domain.models import Signal

API = "/api/v1"


def test_notifications_flow(app, client, trader, make_user):
    me = client.get(f"{API}/auth/me", headers=trader).json()
    other = make_user("trader")[0]
    svc = app.state.services.notifications
    for i in range(3):
        svc.create(me["id"], category="system", severity="info", title=f"Hello {i}", message="")

    assert client.get(f"{API}/notifications/unread-count", headers=trader).json()["unread"] == 3
    items = client.get(f"{API}/notifications", headers=trader).json()["items"]
    assert [n["title"] for n in items] == ["Hello 2", "Hello 1", "Hello 0"]
    nid = items[0]["id"]

    assert client.patch(f"{API}/notifications/{nid}", json={"read": True}, headers=other).status_code == 404
    assert client.patch(f"{API}/notifications/{nid}", json={"read": True}, headers=trader).json()["read"] is True
    assert client.get(f"{API}/notifications", params={"unread": True}, headers=trader).json()["total"] == 2
    client.post(f"{API}/notifications/read-all", headers=trader)
    assert client.get(f"{API}/notifications/unread-count", headers=trader).json()["unread"] == 0
    assert client.delete(f"{API}/notifications/{nid}", headers=other).status_code == 404
    assert client.delete(f"{API}/notifications/{nid}", headers=trader).status_code == 204


def test_signals_deduplicated_and_scoped(app, client, trader, make_user):
    from backend.tests.test_strategies import VALID
    sid = client.post(f"{API}/strategies", json=VALID, headers=trader).json()["id"]
    other = make_user("trader")[0]
    svc = app.state.services.signals
    me = client.get(f"{API}/auth/me", headers=trader).json()
    candle = datetime(2026, 1, 5, 10, tzinfo=timezone.utc)
    kwargs = dict(strategy_id=sid, owner_id=me["id"], symbol="EURUSD", timeframe="H1", direction="BUY", candle_time=candle,
                  entry_reference=1.1, stop_loss_reference=1.09, take_profit_reference=1.12, reasons=["EMA cross"], evidence={})
    first = svc.record(Signal(**kwargs))
    with pytest.raises(ConflictError):  # one signal per strategy, candle and direction
        svc.record(Signal(**kwargs))
    page = client.get(f"{API}/signals", headers=trader).json()
    assert page["total"] == 1 and page["items"][0]["source"] == "MOCK"
    assert client.get(f"{API}/signals", headers=other).json()["total"] == 0
    assert client.get(f"{API}/signals/{first.id}", headers=other).status_code == 404


def test_user_settings(client, trader):
    s = client.get(f"{API}/settings/me", headers=trader).json()
    assert s["default_symbol"] == "EURUSD"
    r = client.put(f"{API}/settings/me", json={**s, "default_symbol": "XAUUSD", "default_timeframe": "M15"}, headers=trader)
    assert r.status_code == 200 and r.json()["default_symbol"] == "XAUUSD"
    assert client.put(f"{API}/settings/me", json={**s, "default_symbol": "NOPE"}, headers=trader).status_code in (404, 422)


def test_system_settings_visible_to_all(client, viewer):
    body = client.get(f"{API}/settings/system", headers=viewer).json()
    assert body["environment"] == "development" and body["live_trading_enabled"] is False
