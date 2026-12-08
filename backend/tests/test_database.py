"""Phase 4: schema, migrations, persistence, relationships, precision, transactions and credentials."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import OperationalError

from backend.core.errors import ConflictError, ServiceUnavailableError
from backend.db import models as m
from backend.db.migrate import current_revision, downgrade, head_revision, upgrade
from backend.db.session import Database, make_engine
from backend.domain.models import Notification, Signal, User
from backend.main import create_app
from backend.repositories import sql as repos
from backend.tests.conftest import PASSWORD, USING_MYSQL, make_settings

API = "/api/v1"
TABLES = {
    "users", "user_sessions", "mt5_accounts", "account_connection_logs", "trading_strategies", "strategy_parameters",
    "market_symbols", "market_candles", "technical_indicators", "ai_analysis", "trading_signals", "risk_profiles",
    "trade_orders", "trade_positions", "trade_executions", "trade_history", "performance_metrics", "notifications",
    "system_settings", "audit_logs",
}
STRATEGY = {
    "name": "EMA", "symbol": "EURUSD", "timeframe": "H1",
    "config": {"entry_rules": [{"side": "BUY", "left": "EMA_FAST", "op": "crosses_above", "right": "EMA_SLOW"}],
               "stop_loss": {"mode": "pips", "value": 20}, "take_profit": {"mode": "rr", "value": 2}, "sessions": ["london"]},
}


@pytest.fixture
def db(app):
    return app.state.services.db


def auth(client, email="db@example.com"):
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD, "display_name": "d"})
    t = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    return {"Authorization": f"Bearer {t['access_token']}"}, t


# ---------------------------------------------------------------- migrations

def test_migrations_create_exactly_the_required_tables(db):
    names = set(inspect(db.engine).get_table_names()) - {"alembic_version"}
    assert names == TABLES
    assert current_revision(db.engine) == head_revision()


def test_models_and_migrations_agree(db):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    with db.engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), m.Base.metadata)
    assert diff == []


@pytest.mark.skipif(USING_MYSQL, reason="exercised on a private SQLite database to leave the shared MySQL schema intact")
def test_downgrade_and_upgrade_round_trip():
    engine = make_engine("sqlite://")
    upgrade(engine)
    downgrade(engine, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    upgrade(engine)
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == TABLES


def test_key_indexes_exist(db):
    insp = inspect(db.engine)
    def indexed(table, cols):
        idx = [tuple(i["column_names"]) for i in insp.get_indexes(table)]
        uq = [tuple(u["column_names"]) for u in insp.get_unique_constraints(table)]
        return any(c[:len(cols)] == tuple(cols) for c in idx + uq)
    assert indexed("users", ["email"])
    assert indexed("user_sessions", ["token_hash"])
    assert indexed("trade_orders", ["owner_id", "client_order_id"])
    assert indexed("trading_signals", ["strategy_id", "symbol", "timeframe", "candle_time", "direction"])
    assert indexed("market_candles", ["symbol", "timeframe", "open_time"])
    assert indexed("notifications", ["user_id", "read", "created_at"])
    assert indexed("audit_logs", ["action", "created_at"])
    assert indexed("trade_history", ["owner_id", "close_time"])


# ---------------------------------------------------------------- persistence across restarts

def test_data_persists_after_restart(tmp_path):
    from pydantic import SecretStr
    key = SecretStr("persistent-secret-key-for-tests-0123456789")
    update = {"secret_key": key}
    if not USING_MYSQL:  # in-memory SQLite dies with its engine; use a file so a "restart" can see the data
        update["database_url"] = SecretStr(f"sqlite:///{tmp_path / 'persist.db'}")
    settings = make_settings().model_copy(update=update)

    with TestClient(create_app(settings)) as c:  # first "process"
        h, t = auth(c)
        assert c.post(f"{API}/strategies", json=STRATEGY, headers=h).status_code == 201
        profile = c.get(f"{API}/risk/profile", headers=h).json() | {"risk_per_trade_percent": 0.75}
        assert c.put(f"{API}/risk/profile", json=profile, headers=h).status_code == 200
        assert c.put(f"{API}/settings/me", json={"default_symbol": "XAUUSD"}, headers=h).status_code == 200
        assert c.post(f"{API}/risk/emergency-stop/engage", json={"reason": "persist"}, headers=h).status_code == 200
        refresh = t["refresh_token"]

    with TestClient(create_app(settings)) as c:  # restarted "process", same database
        login = c.post(f"{API}/auth/login", json={"email": "db@example.com", "password": PASSWORD})
        assert login.status_code == 200 and login.json()["user"]["role"] == "admin"
        h2 = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert [s["name"] for s in c.get(f"{API}/strategies", headers=h2).json()] == ["EMA"]
        assert c.get(f"{API}/risk/profile", headers=h2).json()["risk_per_trade_percent"] == 0.75
        assert c.get(f"{API}/settings/me", headers=h2).json()["default_symbol"] == "XAUUSD"
        state = c.get(f"{API}/risk/emergency-stop", headers=h2).json()
        assert state["active"] is True and state["reason"] == "persist"  # the emergency stop survives a restart
        assert c.post(f"{API}/auth/refresh", json={"refresh_token": refresh}).status_code == 200  # sessions too
        assert c.get(f"{API}/notifications", headers=h2).json()["total"] >= 1
        assert c.get(f"{API}/audit", params={"action": "risk."}, headers=h2).json()["total"] >= 2


# ---------------------------------------------------------------- relationships & integrity

def test_strategy_parameters_are_versioned(client):
    h, _ = auth(client)
    sid = client.post(f"{API}/strategies", json=STRATEGY, headers=h).json()["id"]
    client.patch(f"{API}/strategies/{sid}", json={"description": "name-only change"}, headers=h)
    assert len(client.get(f"{API}/strategies/{sid}/versions", headers=h).json()) == 1
    cfg = {**STRATEGY["config"], "take_profit": {"mode": "rr", "value": 3}}
    client.patch(f"{API}/strategies/{sid}", json={"config": cfg}, headers=h)
    versions = client.get(f"{API}/strategies/{sid}/versions", headers=h).json()
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[0]["parameters"]["take_profit"]["value"] == 3 and versions[1]["parameters"]["take_profit"]["value"] == 2
    assert client.get(f"{API}/strategies/{sid}", headers=h).json()["config"]["take_profit"]["value"] == 3


def test_signal_records_the_strategy_version(app, client):
    h, t = auth(client)
    sid = client.post(f"{API}/strategies", json=STRATEGY, headers=h).json()["id"]
    sig = app.state.services.signals.record(Signal(strategy_id=sid, owner_id=t["user"]["id"], symbol="EURUSD", timeframe="H1",
                                                   direction="BUY", candle_time=datetime(2026, 1, 1, tzinfo=timezone.utc)))
    with app.state.services.db.transaction() as s:
        assert s.get(m.TradingSignalRow, sig.id).strategy_version == 1


def test_duplicate_signal_blocked_by_the_database(app, client, db):
    _, t = auth(client)
    sid = client.post(f"{API}/strategies", json=STRATEGY, headers=auth(client)[0]).json()["id"]
    repo = repos.SignalRepository(db)
    kw = dict(strategy_id=sid, owner_id=t["user"]["id"], symbol="EURUSD", timeframe="H1", direction="SELL",
              candle_time=datetime(2026, 2, 2, tzinfo=timezone.utc))
    repo.add(Signal(**kw))
    with pytest.raises(ConflictError):  # even bypassing the service's own check
        repo.add(Signal(**kw))


def test_foreign_keys_enforced(db):
    users = repos.UserRepository(db)
    u = users.add(User(email="fk@example.com", password_hash="x", display_name="fk"))
    with pytest.raises(ConflictError):  # unknown symbol
        repos.TableRepository(db, m.TradeHistoryRow).create(
            owner_id=u.id, ticket=1, symbol="NOPE", side="BUY", volume=1, open_time=datetime.now(timezone.utc),
            close_time=datetime.now(timezone.utc), open_price=1, close_price=1, profit=0, environment="MOCK")
    with pytest.raises(ConflictError):  # unknown user
        repos.NotificationRepository(db).add(Notification(user_id="missing", category="system", severity="info", title="t", message=""))


def test_deleting_a_user_cascades(app, client, db):
    h, t = auth(client)
    uid = t["user"]["id"]
    client.post(f"{API}/strategies", json=STRATEGY, headers=h)
    client.post(f"{API}/mt5/accounts", json={"login": 5001, "server": "Demo-1", "password": "pw-secret"}, headers=h)
    app.state.services.notifications.create(uid, category="system", severity="info", title="x", message="")
    with db.transaction() as s:
        s.delete(s.get(m.UserRow, uid))
    with db.transaction() as s:
        for model, col in [(m.TradingStrategyRow, "owner_id"), (m.UserSessionRow, "user_id"), (m.NotificationRow, "user_id"),
                           (m.MT5AccountRow, "user_id")]:
            assert s.scalars(select(model).where(getattr(model, col) == uid)).all() == [], model.__tablename__
        assert s.scalars(select(m.StrategyParameterRow)).all() == []
        assert s.scalars(select(m.AuditLogRow).where(m.AuditLogRow.actor_id == uid)).all()  # audit outlives the user


def test_order_idempotency_key_unique_per_owner(db):
    users = repos.UserRepository(db)
    a = users.add(User(email="o1@example.com", password_hash="x", display_name="a"))
    b = users.add(User(email="o2@example.com", password_hash="x", display_name="b"))
    orders = repos.OrderRepository(db)
    from backend.domain.models import OrderRecord
    mk = lambda owner: OrderRecord(owner_id=owner, client_order_id="dup-key-001", symbol="EURUSD", side="BUY",
                                   order_type="MARKET", volume=0.1, status="refused")
    orders.add(mk(a.id))
    orders.add(mk(b.id))  # same key, different owner: fine
    with pytest.raises(ConflictError):
        orders.add(mk(a.id))
    assert orders.get_by_client_id(a.id, "dup-key-001").owner_id == a.id


# ---------------------------------------------------------------- precision and time

def test_decimal_precision_round_trips(db):
    users = repos.UserRepository(db)
    u = users.add(User(email="dec@example.com", password_hash="x", display_name="d"))
    hist = repos.TableRepository(db, m.TradeHistoryRow)
    now = datetime.now(timezone.utc)
    row = hist.create(owner_id=u.id, ticket=987654321012, symbol="BTCUSD", side="SELL", volume=Decimal("0.01"),
                      open_time=now - timedelta(hours=3), close_time=now, open_price=Decimal("64123.45678901"),
                      close_price=Decimal("63999.12345678"), commission=Decimal("-0.7000"), swap=Decimal("-1.2345"),
                      profit=Decimal("1243.3333"), environment="MOCK")
    back = hist.get(row["id"])
    assert back["open_price"] == Decimal("64123.45678901") and back["close_price"] == Decimal("63999.12345678")
    assert back["profit"] == Decimal("1243.3333") and back["swap"] == Decimal("-1.2345")
    assert back["volume"] == Decimal("0.0100") and back["ticket"] == 987654321012


def test_timestamps_are_utc(db):
    users = repos.UserRepository(db)
    tz = timezone(timedelta(hours=5, minutes=30))
    local = datetime(2026, 3, 1, 12, 0, tzinfo=tz)
    u = users.add(User(email="tz@example.com", password_hash="x", display_name="t", created_at=local, last_login_at=local))
    back = users.get(u.id)
    assert back.created_at.tzinfo == timezone.utc and back.created_at == local
    assert back.created_at.hour == 6 and back.created_at.minute == 30
    with pytest.raises(Exception):  # naive datetimes are refused
        users.add(User(email="naive@example.com", password_hash="x", display_name="n", created_at=datetime(2026, 1, 1)))


# ---------------------------------------------------------------- transactions

def test_unit_of_work_rolls_back_everything(db):
    users = repos.UserRepository(db)
    with pytest.raises(RuntimeError):
        with db.unit_of_work():
            users.add(User(email="tx1@example.com", password_hash="x", display_name="a"))
            users.add(User(email="tx2@example.com", password_hash="x", display_name="b"))
            raise RuntimeError("boom")
    assert users.get_by_email("tx1@example.com") is None and users.get_by_email("tx2@example.com") is None


def test_integrity_failure_leaves_no_partial_writes(db):
    users = repos.UserRepository(db)
    users.add(User(email="dup@example.com", password_hash="x", display_name="a"))
    with pytest.raises(ConflictError):
        with db.unit_of_work():
            users.add(User(email="new@example.com", password_hash="x", display_name="n"))
            with db.transaction() as s:  # bypass the repository check to hit the unique index
                s.add(m.UserRow(id="dup-id", email="dup@example.com", password_hash="x", display_name="b"))
                s.flush()
    assert users.get_by_email("new@example.com") is None
    assert users.count() == 1


class _Orig(Exception):
    pass


def _transient(code):
    return OperationalError("stmt", {}, _Orig(code, "simulated"))


def test_transient_errors_are_retried(db):
    calls = {"n": 0}
    def flaky(session):
        calls["n"] += 1
        if calls["n"] < 3:
            raise _transient(1213)  # deadlock
        return "ok"
    assert db.run(flaky) == "ok" and calls["n"] == 3


def test_persistent_failure_becomes_503(app, client, monkeypatch):
    h, _ = auth(client)
    monkeypatch.setattr(app.state.services.db, "transaction", _raising_transaction)
    r = client.get(f"{API}/strategies", headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "simulated" not in r.text


def _raising_transaction():
    import contextlib
    @contextlib.contextmanager
    def cm():
        raise _transient(2013)
        yield  # pragma: no cover
    return cm()


def test_health_reports_database_down(app, client, monkeypatch):
    monkeypatch.setattr(app.state.services.db, "ping", lambda: False)
    body = client.get(f"{API}/health").json()
    assert body["status"] == "degraded" and body["database"] == "unavailable"


# ---------------------------------------------------------------- secrets at rest

def test_passwords_are_hashed_at_rest(client, db):
    auth(client)
    with db.transaction() as s:
        h = s.scalar(select(m.UserRow.password_hash))
    assert h.startswith("$argon2id$") and PASSWORD not in h


def test_mt5_password_encrypted_and_never_returned(app, client, db):
    h, _ = auth(client)
    r = client.post(f"{API}/mt5/accounts", json={"label": "Demo", "login": 12345678, "server": "Broker-Demo",
                                                 "password": "Broker-Pass-123"}, headers=h)
    assert r.status_code == 201, r.text
    acc = r.json()
    assert acc["has_password"] is True and "password" not in acc and "Broker-Pass-123" not in r.text
    assert "Broker-Pass-123" not in client.get(f"{API}/mt5/accounts", headers=h).text
    assert "Broker-Pass-123" not in client.get(f"{API}/audit", headers=h).text
    with db.transaction() as s:
        stored = s.get(m.MT5AccountRow, acc["id"]).password_ciphertext
        user_cols = {c.key for c in m.UserRow.__table__.columns}
    assert "Broker-Pass-123" not in stored and stored.startswith("gAAAA")  # Fernet token
    assert not any("mt5" in c or "broker" in c for c in user_cols)  # credentials are not on the users table
    svc = app.state.services.mt5_accounts
    assert svc.credentials_for_connector(acc["id"])["password"] == "Broker-Pass-123"

    client.patch(f"{API}/mt5/accounts/{acc['id']}", json={"password": "New-Pass-456"}, headers=h)
    assert svc.credentials_for_connector(acc["id"])["password"] == "New-Pass-456"


def test_mt5_ciphertext_bound_to_its_row(app, client, db):
    from backend.core.crypto import CredentialError
    h, _ = auth(client)
    a = client.post(f"{API}/mt5/accounts", json={"login": 1, "server": "S1", "password": "pw-a"}, headers=h).json()
    b = client.post(f"{API}/mt5/accounts", json={"login": 2, "server": "S1", "password": "pw-b"}, headers=h).json()
    with db.transaction() as s:
        s.get(m.MT5AccountRow, b["id"]).password_ciphertext = s.get(m.MT5AccountRow, a["id"]).password_ciphertext
    with pytest.raises(CredentialError):
        app.state.services.mt5_accounts.credentials_for_connector(b["id"])


def test_mt5_accounts_are_private(client):
    h1, _ = auth(client, "first@example.com")
    h2, _ = auth(client, "second@example.com")
    acc = client.post(f"{API}/mt5/accounts", json={"login": 7, "server": "S", "password": "p"}, headers=h1).json()
    assert client.get(f"{API}/mt5/accounts", headers=h2).json() == []
    assert client.get(f"{API}/mt5/accounts/{acc['id']}", headers=h2).status_code == 404
    assert client.delete(f"{API}/mt5/accounts/{acc['id']}", headers=h2).status_code == 404
    assert client.delete(f"{API}/mt5/accounts/{acc['id']}", headers=h1).status_code == 204
    dup = {"login": 9, "server": "S", "password": "p"}
    assert client.post(f"{API}/mt5/accounts", json=dup, headers=h1).status_code == 201
    assert client.post(f"{API}/mt5/accounts", json=dup, headers=h1).status_code == 409


def test_credential_key_rotation():
    from backend.core.crypto import CredentialCipher
    old, new = CredentialCipher.generate_key(), CredentialCipher.generate_key()
    token = CredentialCipher([old]).encrypt("secret", record_id="r1")
    rotated = CredentialCipher([new, old])
    assert rotated.decrypt(token, record_id="r1") == "secret"
    fresh = rotated.rotate(token)
    assert CredentialCipher([new]).decrypt(fresh, record_id="r1") == "secret"


def test_audit_log_is_append_only(db):
    repo = repos.AuditRepository(db)
    with pytest.raises(PermissionError):
        repo.delete("x")
    with pytest.raises(PermissionError):
        repo.update(None)


# ---------------------------------------------------------------- later-phase tables

def test_candles_upsert_is_idempotent(db):
    candles = repos.CandleRepository(db)
    t0 = datetime(2026, 1, 5, tzinfo=timezone.utc)
    bars = [{"time": t0 + timedelta(hours=i), "open": Decimal("1.1"), "high": Decimal("1.2"), "low": Decimal("1.0"),
             "close": Decimal("1.15"), "tick_volume": 10} for i in range(5)]
    candles.upsert_many("EURUSD", "H1", bars, "MOCK")
    bars[0]["close"] = Decimal("1.17")
    candles.upsert_many("EURUSD", "H1", bars, "MOCK")
    stored = candles.range("EURUSD", "H1", t0, t0 + timedelta(days=1), "MOCK")
    assert len(stored) == 5 and stored[0]["close"] == Decimal("1.17")
    assert candles.range("EURUSD", "H1", t0, t0 + timedelta(days=1), "MT5_DEMO") == []  # sources never mix


def test_position_execution_history_chain(app, db):
    users = repos.UserRepository(db)
    u = users.add(User(email="chain@example.com", password_hash="x", display_name="c"))
    t = app.state.services.tables
    from backend.domain.models import OrderRecord
    order = repos.OrderRepository(db).add(OrderRecord(owner_id=u.id, client_order_id="chain-0001", symbol="EURUSD",
                                                      side="BUY", order_type="MARKET", volume=0.1, status="filled"))
    now = datetime.now(timezone.utc)
    pos = t["trade_positions"].create(owner_id=u.id, order_id=order.id, ticket=111, symbol="EURUSD", side="BUY",
                                      volume=Decimal("0.1"), open_price=Decimal("1.08500"), environment="MOCK", opened_at=now)
    t["trade_executions"].create(order_id=order.id, position_id=pos["id"], deal_ticket=222, symbol="EURUSD", side="BUY",
                                 entry="IN", volume=Decimal("0.1"), price=Decimal("1.08502"), slippage_points=2,
                                 environment="MOCK", executed_at=now)
    t["trade_history"].create(owner_id=u.id, position_id=pos["id"], ticket=111, symbol="EURUSD", side="BUY",
                              volume=Decimal("0.1"), open_time=now, close_time=now + timedelta(hours=1),
                              open_price=Decimal("1.085"), close_price=Decimal("1.086"), profit=Decimal("10"), environment="MOCK")
    t["trade_positions"].update(pos["id"], status="closed", closed_at=now + timedelta(hours=1))
    assert t["trade_executions"].count(order_id=order.id) == 1
    assert t["trade_history"].list(owner_id=u.id)[0]["position_id"] == pos["id"]
    assert t["trade_positions"].get(pos["id"])["status"] == "closed"
    with pytest.raises(ConflictError):  # one execution per broker deal
        t["trade_executions"].create(order_id=order.id, deal_ticket=222, symbol="EURUSD", side="BUY", entry="IN",
                                     volume=Decimal("0.1"), price=Decimal("1.1"), environment="MOCK", executed_at=now)


def test_ai_analysis_and_indicators_and_metrics(app, db):
    t = app.state.services.tables
    users = repos.UserRepository(db)
    u = users.add(User(email="ai@example.com", password_hash="x", display_name="a"))
    a = t["ai_analysis"].create(user_id=u.id, symbol="XAUUSD", timeframe="H4", model="test-model", direction="HOLD",
                                confidence=Decimal("55.50"), summary="Mixed signals", reasons=["range"], risks=["news"],
                                input_hash="0" * 64, source="MOCK")
    assert t["ai_analysis"].get(a["id"])["confidence"] == Decimal("55.5")
    with pytest.raises(ConflictError):  # confidence must be 0..100
        t["ai_analysis"].create(user_id=u.id, symbol="XAUUSD", timeframe="H4", model="m", direction="HOLD",
                                confidence=Decimal("150"), summary="", reasons=[], risks=[], input_hash="1" * 64, source="MOCK")
    ct = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t["technical_indicators"].create(symbol="EURUSD", timeframe="H1", candle_time=ct, name="EMA", params_key="period=20",
                                     parameters={"period": 20}, value={"value": 1.0845}, source="MOCK")
    with pytest.raises(ConflictError):
        t["technical_indicators"].create(symbol="EURUSD", timeframe="H1", candle_time=ct, name="EMA", params_key="period=20",
                                         parameters={"period": 20}, value={"value": 1.0}, source="MOCK")
    t["performance_metrics"].create(owner_id=u.id, scope="all", environment="MOCK", period="month", period_start=ct,
                                    period_end=ct + timedelta(days=31), trades=10, wins=4, losses=6, gross_profit=Decimal("600"),
                                    gross_loss=Decimal("-450"), net_profit=Decimal("150"), max_drawdown=Decimal("200"),
                                    win_rate=Decimal("40"), profit_factor=Decimal("1.3333"), expectancy=Decimal("15"))
    assert t["performance_metrics"].count(owner_id=u.id) == 1


def test_symbols_synced_from_provider(app):
    symbols = {s["symbol"]: s for s in app.state.services.tables["market_symbols"].list()}
    assert {"EURUSD", "XAUUSD", "BTCUSD"} <= set(symbols)
    assert symbols["EURUSD"]["source"] == "MOCK"


# ---------------------------------------------------------------- seed

def test_seed_is_idempotent(tmp_path, monkeypatch):
    if USING_MYSQL:
        pytest.skip("seed is exercised on SQLite to keep the shared MySQL database clean")
    from pydantic import SecretStr
    from backend.db.seed import seed
    import io
    settings = make_settings().model_copy(update={"database_url": SecretStr(f"sqlite:///{tmp_path / 'seed.db'}")})
    first = seed(settings, password="Seed-Password-77", out=io.StringIO())
    second = seed(settings, password="Seed-Password-77", out=io.StringIO())
    assert len(first["created"]) == 3 and second["created"] == []
    db = Database(make_engine(f"sqlite:///{tmp_path / 'seed.db'}"))
    with db.transaction() as s:
        assert s.scalar(text("SELECT COUNT(*) FROM users")) == 3
        assert s.scalar(text("SELECT COUNT(*) FROM strategy_parameters")) == 2
        assert s.scalar(text("SELECT role FROM users WHERE email='viewer@example.com'")) == "viewer"
    db.dispose()


def test_seed_refuses_outside_development():
    from backend.db.seed import seed
    from backend.core.config import Environment
    settings = make_settings().model_copy(update={"app_env": Environment.PRODUCTION})
    with pytest.raises(SystemExit):
        seed(settings, password="Seed-Password-77")
