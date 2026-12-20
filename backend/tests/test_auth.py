import logging

from tests.conftest import ARTICLE


def register(client, email="new@example.com", password="password123"):
    return client.post("/auth/register", json={"email": email, "password": password})


def login(client, email="new@example.com", password="password123"):
    return client.post("/auth/login", data={"username": email, "password": password})


def test_register_login_me(client):
    assert register(client).status_code == 201
    r = login(client)
    assert r.status_code == 200 and {"access_token", "refresh_token"} <= set(r.json())
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["email"] == "new@example.com" and me.json()["role"] == "registered"


def test_duplicate_email_is_409_and_case_insensitive(client):
    register(client)
    assert register(client, "NEW@example.com").status_code == 409


def test_bad_credentials_and_short_password(client):
    register(client)
    assert login(client, password="wrong-password").status_code == 401
    assert login(client, email="nobody@example.com").status_code == 401
    assert register(client, "x@example.com", "short").status_code == 422


def test_protected_endpoints_need_a_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/history", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_refresh_token_flow_and_access_token_cannot_refresh(client):
    register(client)
    tokens = login(client).json()
    ok = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ok.status_code == 200
    bad = client.post("/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert bad.status_code == 401
    # a refresh token must not work as an access token
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}).status_code == 401


def test_delete_account_removes_history(client, make_user, analyze):
    uid, headers = make_user()
    analyze("text", ARTICLE, headers)
    assert client.delete("/auth/me", headers=headers).status_code == 204
    from app.db.session import SessionLocal
    from app.models import AnalysisRequest, User

    with SessionLocal() as db:
        assert db.get(User, uid) is None
        assert db.query(AnalysisRequest).count() == 0


def test_password_reset_flow(client, caplog):
    register(client)
    with caplog.at_level(logging.WARNING):
        r = client.post("/auth/forgot-password", json={"email": "new@example.com"})
    assert r.status_code == 202
    token = caplog.text.split("reset_token=")[1].split()[0]
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "brand-new-pass"}).status_code == 200
    assert login(client, password="brand-new-pass").status_code == 200
    assert login(client).status_code == 401
    # single use
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "another-pass1"}).status_code == 400


def test_forgot_password_does_not_reveal_unknown_emails(client):
    r = client.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 202
