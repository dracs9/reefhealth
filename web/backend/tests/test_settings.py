"""Account settings: profile, password change, account deletion."""

from __future__ import annotations

from app.storage.base import get_storage
from tests.conftest import auth, signup
from tests.test_analyses import _upload


def test_update_profile(client, outbox):
    s = signup(client)
    r = client.patch("/me", headers=auth(s), json={"name": "  Ana Reyes ", "organization": "Reef Lab"})
    assert r.status_code == 200 and r.json()["name"] == "Ana Reyes" and r.json()["organization"] == "Reef Lab"
    r = client.patch("/me", headers=auth(s), json={"organization": ""})
    assert r.json()["organization"] is None and r.json()["name"] == "Ana Reyes"
    assert client.patch("/me", headers=auth(s), json={"name": ""}).status_code == 422


def test_password_change_signs_out_other_sessions(client, outbox):
    s = signup(client)
    other_device = client.__class__(client.app)
    other_device.post("/auth/login", json={"email": "ana@example.org", "password": "correct horse battery"})
    assert other_device.cookies.get("ma_refresh")

    bad = client.post("/me/password", headers=auth(s),
                      json={"current_password": "nope", "new_password": "another long password"})
    assert bad.status_code == 400

    r = client.post("/me/password", headers=auth(s),
                    json={"current_password": "correct horse battery", "new_password": "another long password"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.post("/auth/refresh").status_code == 200          # this session continues
    assert other_device.post("/auth/refresh").status_code == 401    # the other one is out
    assert client.post("/auth/login", json={"email": "ana@example.org",
                                            "password": "another long password"}).status_code == 200


def test_delete_account_removes_everything(client, outbox, reef_wav):
    s = signup(client)
    site = client.post("/sites", headers=auth(s), json={"name": "Mine"}).json()
    key = _upload(client, s, reef_wav)
    aid = client.post("/analyses", headers=auth(s),
                      json={"object_key": key, "filename": reef_wav.name, "site_id": site["id"]}).json()["id"]
    spec_key = f"spectrograms/{s['user']['id']}/{aid}.png"
    storage = get_storage()
    assert storage.size(key) is not None and storage.size(spec_key) is not None

    survivor = signup(client, "keep@example.org")
    assert client.request("DELETE", "/me", headers=auth(s), json={"password": "wrong"}).status_code == 400

    r = client.request("DELETE", "/me", headers=auth(s), json={"password": "correct horse battery"})
    assert r.status_code == 204
    assert any(c.startswith("ma_session=") and "Max-Age=0" in c for c in r.headers.get_list("set-cookie"))
    assert storage.size(key) is None and storage.size(spec_key) is None
    assert client.get("/me", headers=auth(s)).status_code == 401
    assert client.post("/auth/login", json={"email": "ana@example.org",
                                            "password": "correct horse battery"}).status_code == 401
    # Other users are untouched.
    assert client.get("/me", headers=auth(survivor)).status_code == 200
