"""Authentication: registration, login, token rotation, sessions, roles."""

from backend.tests.conftest import PASSWORD

API = "/api/v1"


def register(client, email, password=PASSWORD):
    return client.post(f"{API}/auth/register", json={"email": email, "password": password, "display_name": "T"})


def login(client, email, password=PASSWORD):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_first_user_is_admin_then_traders(client):
    a = register(client, "Admin@Example.com")
    assert a.status_code == 201 and a.json()["role"] == "admin" and a.json()["email"] == "admin@example.com"
    assert "password" not in a.text and "hash" not in a.text
    assert register(client, "second@example.com").json()["role"] == "trader"


def test_duplicate_email_conflicts(client):
    register(client, "a@example.com")
    r = register(client, "A@example.com")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"


def test_weak_password_rejected_with_reasons(client):
    r = register(client, "a@example.com", "short")
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "VALIDATION_FAILED" and body["error"]["details"]
    assert register(client, "robert@example.com", "xRobert12345").status_code == 422  # contains the email local part


def test_login_and_me(client):
    register(client, "a@example.com")
    r = login(client, "a@example.com")
    assert r.status_code == 200
    t = r.json()
    assert t["token_type"] == "bearer" and t["refresh_token"] and t["user"]["email"] == "a@example.com"
    me = client.get(f"{API}/auth/me", headers=bearer(t))
    assert me.status_code == 200 and me.json()["email"] == "a@example.com"


def test_bad_credentials_are_indistinguishable(client):
    register(client, "a@example.com")
    wrong_pw, no_user = login(client, "a@example.com", "Wrong-Password-1"), login(client, "nobody@example.com")
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json()["error"]["message"] == no_user.json()["error"]["message"]


def test_login_rate_limited(client, settings):
    register(client, "a@example.com")
    for _ in range(settings.login_rate_limit):
        assert login(client, "a@example.com", "Wrong-Password-1").status_code == 401
    r = login(client, "a@example.com")  # even the right password is refused while limited
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_protected_routes_require_a_valid_token(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    r = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert r.headers.get("WWW-Authenticate", "").startswith("Bearer")


def test_token_signed_with_other_key_rejected(client):
    import jwt
    forged = jwt.encode({"sub": "x", "exp": 9999999999}, "another-secret-another-secret-123", algorithm="HS256")
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_refresh_rotates_and_reuse_revokes_family(client):
    register(client, "a@example.com")
    t1 = login(client, "a@example.com").json()
    t2 = client.post(f"{API}/auth/refresh", json={"refresh_token": t1["refresh_token"]}).json()
    assert t2["refresh_token"] != t1["refresh_token"]
    assert client.get(f"{API}/auth/me", headers=bearer(t2)).status_code == 200
    # Replaying the old refresh token looks like theft: it fails and ends the whole session family.
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t1["refresh_token"]}).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer(t2)).status_code == 401


def test_logout_ends_only_that_session(client):
    register(client, "a@example.com")
    s1, s2 = login(client, "a@example.com").json(), login(client, "a@example.com").json()
    assert client.post(f"{API}/auth/logout", json={"refresh_token": s1["refresh_token"]}, headers=bearer(s1)).status_code == 204
    assert client.get(f"{API}/auth/me", headers=bearer(s1)).status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer(s2)).status_code == 200


def test_logout_all_and_password_change_end_sessions(client):
    register(client, "a@example.com")
    s1, s2 = login(client, "a@example.com").json(), login(client, "a@example.com").json()
    assert client.post(f"{API}/auth/logout-all", headers=bearer(s1)).status_code == 200
    assert client.get(f"{API}/auth/me", headers=bearer(s2)).status_code == 401

    s3 = login(client, "a@example.com").json()
    bad = client.post(f"{API}/auth/change-password", json={"current_password": "nope-Nope-1", "new_password": "Brand-New-Pass-2"}, headers=bearer(s3))
    assert bad.status_code == 401
    ok = client.post(f"{API}/auth/change-password", json={"current_password": PASSWORD, "new_password": "Brand-New-Pass-2"}, headers=bearer(s3))
    assert ok.status_code == 204
    assert client.get(f"{API}/auth/me", headers=bearer(s3)).status_code == 401
    assert login(client, "a@example.com").status_code == 401
    assert login(client, "a@example.com", "Brand-New-Pass-2").status_code == 200


def test_registration_can_be_closed_by_admin(client, admin):
    r = client.patch(f"{API}/settings/system", json={"allow_registration": False}, headers=admin)
    assert r.status_code == 200 and r.json()["settings"]["allow_registration"] is False
    assert register(client, "late@example.com").status_code == 403


def test_role_permissions(client, admin, trader, viewer):
    assert client.get(f"{API}/users", headers=admin).status_code == 200
    assert client.get(f"{API}/users", headers=trader).status_code == 403
    assert client.get(f"{API}/audit", headers=trader).status_code == 403
    assert client.patch(f"{API}/settings/system", json={"allow_registration": False}, headers=trader).status_code == 403
    # Viewers read but cannot change trading configuration.
    assert client.get(f"{API}/risk/profile", headers=viewer).status_code == 200
    r = client.post(f"{API}/strategies", json={}, headers=viewer)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"


def test_admin_safeguards(client, admin):
    me = client.get(f"{API}/auth/me", headers=admin).json()
    r = client.patch(f"{API}/users/{me['id']}", json={"role": "viewer"}, headers=admin)
    assert r.status_code in (403, 409, 422)
    assert client.get(f"{API}/auth/me", headers=admin).json()["role"] == "admin"


def test_deactivated_user_loses_access(client, admin, make_user):
    headers, tokens = make_user()
    uid = tokens["user"]["id"]
    assert client.patch(f"{API}/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401
    assert login(client, tokens["user"]["email"]).status_code == 401


def test_auth_events_are_audited(client, admin):
    login(client, "nobody@example.com", "Wrong-Password-1")
    items = client.get(f"{API}/audit", params={"action": "auth."}, headers=admin).json()["items"]
    actions = {(i["action"], i["outcome"]) for i in items}
    assert ("auth.register", "success") in actions and ("auth.login", "failure") in actions
    assert all("Correct-Horse" not in str(i) for i in items)
