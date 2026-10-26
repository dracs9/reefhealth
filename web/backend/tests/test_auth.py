from __future__ import annotations

import re

from tests.conftest import auth, signup


def _token(mail: dict) -> str:
    match = re.search(r"/(?:verify-email|reset-password)/(\S+)", mail["body"])
    assert match is not None
    return match.group(1)


def test_signup_login_me(client, outbox):
    s = signup(client)
    assert s["user"]["email_verified"] is False
    assert client.get("/me", headers=auth(s)).json()["email"] == "ana@example.org"
    assert outbox and "verify-email" in outbox[0]["body"]

    assert client.post("/auth/login", json={"email": "ANA@example.org",
                                            "password": "wrong password"}).status_code == 401
    r = client.post("/auth/login", json={"email": "ANA@example.org",
                                         "password": "correct horse battery"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_duplicate_and_consent(client, outbox):
    signup(client)
    r = client.post("/auth/signup", json={"name": "B", "email": "ana@example.org",
                                          "password": "x" * 10, "consent": True})
    assert r.status_code == 409
    r = client.post("/auth/signup", json={"name": "B", "email": "b@example.org",
                                          "password": "x" * 10, "consent": False})
    assert r.status_code == 422


def test_me_requires_token(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_refresh_rotates_and_old_token_dies(client, outbox):
    signup(client)
    old = client.cookies.get("ma_refresh")
    r = client.post("/auth/refresh")
    assert r.status_code == 200
    assert client.cookies.get("ma_refresh") != old
    # Replaying the rotated-out token fails.
    client.cookies.clear()
    client.cookies.set("ma_refresh", old, path="/auth")
    r = client.post("/auth/refresh")
    assert r.status_code == 401
    # The failed refresh clears both cookies, so the frontend middleware stops
    # treating the browser as signed in.
    cleared = r.headers.get_list("set-cookie")
    assert any(c.startswith("ma_session=") and "Max-Age=0" in c for c in cleared)
    assert any(c.startswith("ma_refresh=") and "Max-Age=0" in c for c in cleared)


def test_logout_revokes(client, outbox):
    signup(client)
    token = client.cookies.get("ma_refresh")
    assert client.post("/auth/logout").status_code == 204
    client.cookies.clear()
    client.cookies.set("ma_refresh", token, path="/auth")
    assert client.post("/auth/refresh").status_code == 401


def test_verify_email(client, outbox):
    s = signup(client)
    r = client.post("/auth/verify-email", json={"token": _token(outbox[0])})
    assert r.status_code == 200 and r.json()["email_verified"] is True
    assert client.get("/me", headers=auth(s)).json()["email_verified"] is True
    # Single use.
    assert client.post("/auth/verify-email", json={"token": _token(outbox[0])}).status_code == 400


def test_password_reset(client, outbox):
    signup(client)
    r = client.post("/auth/forgot-password", json={"email": "nobody@example.org"})
    assert r.status_code == 202 and len(outbox) == 1        # no mail for unknown accounts
    client.post("/auth/forgot-password", json={"email": "ana@example.org"})
    r = client.post("/auth/reset-password", json={"token": _token(outbox[-1]),
                                                  "password": "a brand new password"})
    assert r.status_code == 200
    assert client.post("/auth/login", json={"email": "ana@example.org",
                                            "password": "a brand new password"}).status_code == 200
