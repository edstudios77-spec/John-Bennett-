"""Configuration refuses unsafe production setups; secrets never reach responses."""

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from backend.core.config import Settings

STRONG = "k" * 48


def prod(**kw):
    base = dict(_env_file=None, app_env="production", secret_key=STRONG, data_mode="mt5",
                cors_origins="https://app.example.com", database_url="mysql+pymysql://u:p@db.internal/trading",
                credentials_keys=Fernet.generate_key().decode())
    return Settings(**{**base, **kw})


def test_valid_production_config():
    s = prod()
    assert s.live_trading_enabled is False and not s.is_development


@pytest.mark.parametrize("override", [
    {"data_mode": "mock"},                 # generated prices must never look live
    {"secret_key": None},
    {"secret_key": "short"},
    {"cors_origins": "*"},
    {"database_url": None},                # production data must live in MySQL
    {"database_url": "sqlite:///x.db"},
    {"credentials_keys": None},            # MT5 passwords must be encryptable
])
def test_unsafe_production_config_refused(override):
    with pytest.raises(ValidationError):
        prod(**override)


def test_development_generates_a_stable_key():
    s = Settings(_env_file=None)
    k = s.resolved_secret_key()
    assert len(k) >= 32 and k == s.resolved_secret_key()
    assert Settings(_env_file=None).resolved_secret_key() != k


def test_secret_not_in_repr():
    assert STRONG not in repr(prod())


def test_hsts_only_outside_development():
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from backend.db.session import Database, make_engine
    from backend.tests.conftest import make_settings
    assert "Strict-Transport-Security" not in TestClient(create_app(make_settings())).get("/api/v1/health").headers
    from backend.engine.market_data.mock import MockMarketDataProvider
    from backend.services.container import build_services
    # Production needs the MT5 connector (Phase 5); inject a provider so the middleware can be checked in isolation.
    p = prod()
    from backend.db.migrate import upgrade
    db = Database(make_engine("sqlite://"))
    upgrade(db.engine)  # production never auto-migrates: the schema is prepared as a deployment step
    app = create_app(p, services=build_services(p, provider=MockMarketDataProvider(), db=db))
    assert "Strict-Transport-Security" in TestClient(app).get("/api/v1/health").headers


def test_production_refuses_to_start_on_an_unmigrated_database():
    from backend.db.session import Database, make_engine
    from backend.engine.market_data.mock import MockMarketDataProvider
    from backend.services.container import build_services
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        build_services(prod(), provider=MockMarketDataProvider(), db=Database(make_engine("sqlite://")))


def test_mt5_mode_fails_loudly_until_connector_exists():
    from backend.services.container import build_services
    with pytest.raises(RuntimeError, match="Phase 5"):
        build_services(prod())
