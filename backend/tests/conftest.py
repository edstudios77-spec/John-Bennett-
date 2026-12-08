"""Shared fixtures: an app with fresh in-memory state per test, and helpers to create users."""

import itertools

import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app

PASSWORD = "Correct-Horse-9"
_counter = itertools.count()


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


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
