"""WebSocket: authentication, subscriptions, live mock quotes and per-user events."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.core.config import Settings
from backend.main import create_app
from backend.tests.conftest import PASSWORD, make_settings

WS = "/api/v1/ws"


@pytest.fixture
def settings():
    return make_settings(mock_tick_interval_seconds=0.05, ws_auth_timeout_seconds=1, ws_max_subscriptions=3)


def token(client, email="ws@example.com"):
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "display_name": "ws"})
    return client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()


def connect(client, access_token):
    ws = client.websocket_connect(WS)
    conn = ws.__enter__()
    conn.send_json({"type": "auth", "token": access_token})
    welcome = conn.receive_json()
    return ws, conn, welcome


def next_of(conn, kind, channel=None, limit=50):
    for _ in range(limit):
        msg = conn.receive_json()
        if msg["type"] == kind and (channel is None or msg.get("channel") == channel):
            return msg
    raise AssertionError(f"no {kind} {channel} message")


def test_rejects_bad_token(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "auth", "token": "garbage"})
        assert ws.receive_json()["code"] == "UNAUTHENTICATED"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 4401


def test_first_message_must_be_auth(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "subscribe", "channels": ["system"]})
        assert ws.receive_json()["code"] == "UNAUTHENTICATED"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 4401


def test_auth_timeout(client):
    with client.websocket_connect(WS) as ws:
        assert ws.receive_json()["code"] == "AUTH_TIMEOUT"
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 4408


def test_disallowed_origin_rejected(client):
    with pytest.raises(WebSocketDisconnect) as e:
        with client.websocket_connect(WS, headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_json()
    assert e.value.code == 4403


def test_welcome_ping_and_subscription_rules(client):
    ws, conn, welcome = connect(client, token(client)["access_token"])
    try:
        assert welcome["type"] == "welcome" and welcome["user"]["role"] == "admin" and welcome["data_source"] == "MOCK"
        conn.send_json({"type": "ping"})
        assert next_of(conn, "pong")
        conn.send_json({"type": "subscribe", "channels": ["quotes:NOPE"]})
        assert next_of(conn, "error")["code"] == "UNKNOWN_CHANNEL"
        conn.send_json({"type": "subscribe", "channels": ["quotes:EURUSD", "quotes:GBPUSD", "quotes:USDJPY", "quotes:XAUUSD"]})
        assert next_of(conn, "error")["code"] == "TOO_MANY_SUBSCRIPTIONS"
        conn.send_text("not json")
        assert next_of(conn, "error")["code"] == "BAD_MESSAGE"
        conn.send_json({"type": "subscribe", "channels": ["system", "notifications"]})
        assert next_of(conn, "subscribed")["channels"] == ["notifications", "system"]
        conn.send_json({"type": "unsubscribe", "channels": ["system"]})
        assert next_of(conn, "subscribed")["channels"] == ["notifications"]
    finally:
        ws.__exit__(None, None, None)


def test_streams_mock_quotes(client):
    ws, conn, _ = connect(client, token(client)["access_token"])
    try:
        conn.send_json({"type": "subscribe", "channels": ["quotes:EURUSD"]})
        next_of(conn, "subscribed")
        q = next_of(conn, "event", "quotes:EURUSD")
        assert q["data"]["symbol"] == "EURUSD" and q["data"]["source"] == "MOCK" and q["data"]["ask"] > q["data"]["bid"]
    finally:
        ws.__exit__(None, None, None)


def test_user_events_are_private(app, client):
    a = token(client, "alice@example.com")
    b = token(client, "bobby@example.com")
    wa, ca, _ = connect(client, a["access_token"])
    wb, cb, _ = connect(client, b["access_token"])
    try:
        for c in (ca, cb):
            c.send_json({"type": "subscribe", "channels": ["notifications", "system"]})
            next_of(c, "subscribed")
        app.state.services.notifications.create(a["user"]["id"], category="system", severity="info", title="for alice", message="")
        assert next_of(ca, "event", "notifications")["data"]["title"] == "for alice"
        # Bob sees nothing on notifications; the next thing he gets is the reply to his ping.
        cb.send_json({"type": "ping"})
        assert cb.receive_json()["type"] == "pong"

        # The emergency stop goes to everyone on the system channel.
        r = client.post("/api/v1/risk/emergency-stop/engage", json={"reason": "ws test"},
                        headers={"Authorization": f"Bearer {a['access_token']}"})
        assert r.status_code == 200
        data = next_of(cb, "event", "system")["data"]
        assert data["event"] == "emergency_stop" and data["state"]["active"] is True
    finally:
        wa.__exit__(None, None, None)
        wb.__exit__(None, None, None)


def test_logged_out_session_cannot_reauthenticate(client):
    t = token(client)
    ws, conn, _ = connect(client, t["access_token"])
    try:
        client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {t['access_token']}"})
        conn.send_json({"type": "auth", "token": t["access_token"]})
        assert next_of(conn, "error")["code"] == "UNAUTHENTICATED"
    finally:
        ws.__exit__(None, None, None)
