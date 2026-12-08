"""Shared fixtures: an app with a fresh, migrated database per test, and helpers to create users.

By default each test gets its own in-memory SQLite database, built by the real Alembic migrations.
Set TEST_DATABASE_URL to run the whole suite against MySQL instead, e.g.
    TEST_DATABASE_URL="mysql+pymysql://user:pass@127.0.0.1:3306/trading_test?charset=utf8mb4" pytest
The MySQL database is migrated once and emptied before every test. Never point it at real data.
"""

import itertools
import os

import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app

PASSWORD = "Correct-Horse-9"
_counter = itertools.count()
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite://")
USING_MYSQL = TEST_DATABASE_URL.startswith("mysql")


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, database_url=TEST_DATABASE_URL, **overrides)


@pytest.fixture(scope="session")
def _mysql_schema():
    if not USING_MYSQL:
        yield None
        return
    from backend.db.migrate import upgrade
    from backend.db.models import Base
    from backend.db.session import make_engine
    engine = make_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:  # start from nothing, then build with the real migrations
        conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS=0")
        for table in list(Base.metadata.tables) + ["alembic_version"]:
            conn.exec_driver_sql(f"DROP TABLE IF EXISTS `{table}`")
        conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS=1")
    upgrade(engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_database(_mysql_schema):
    if _mysql_schema is not None:
        from backend.db.models import Base
        with _mysql_schema.begin() as conn:
            conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS=0")
            for table in Base.metadata.tables:
                conn.exec_driver_sql(f"DELETE FROM `{table}`")
            conn.exec_driver_sql("SET FOREIGN_KEY_CHECKS=1")
    yield


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as c:  # runs the lifespan (event loop binding, ticker)
        yield c


@pytest.fixture
def make_user(client):
    """Register and log in a user; returns (headers, tokens). Role is set via the first (admin) user."""
    state = {}

    def _make(role: str | None = None, email: str | None = None):
        email = email or f"user{next(_counter)}@example.com"
        r = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "display_name": email.split("@")[0]})
        assert r.status_code == 201, r.text
        uid = r.json()["id"]
        tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        if "admin" not in state:
            state["admin"] = headers
        if role and role != tokens["user"]["role"]:
            r = client.patch(f"/api/v1/users/{uid}", json={"role": role}, headers=state["admin"])
            assert r.status_code == 200, r.text
        return headers, tokens

    return _make


@pytest.fixture
def admin(make_user):
    return make_user()[0]


@pytest.fixture
def trader(admin, make_user):
    return make_user("trader")[0]


@pytest.fixture
def viewer(admin, make_user):
    return make_user("viewer")[0]
