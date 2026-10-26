"""Public share links: report + audio, never coordinates, notes or owner."""

from __future__ import annotations

from tests.conftest import auth, signup
from tests.test_analyses import _upload


def _shared_analysis(client, reef_wav):
    s = signup(client)
    site = client.post("/sites", headers=auth(s),
                       json={"name": "Secret reef", "lat": -4.123456, "lon": 119.654321}).json()
    key = _upload(client, s, reef_wav)
    aid = client.post("/analyses", headers=auth(s), json={
        "object_key": key, "filename": reef_wav.name, "site_id": site["id"],
        "metadata": {"notes": "anchored off the private pier", "hydrophone": "HydroMoth"},
    }).json()["id"]
    return s, aid


def test_share_create_view_revoke(client, outbox, reef_wav):
    s, aid = _shared_analysis(client, reef_wav)
    share = client.post(f"/analyses/{aid}/share", headers=auth(s)).json()
    assert share["url"].endswith(f"/r/{share['token']}") and len(share["token"]) >= 30
    # Idempotent: a second call returns the same link.
    assert client.post(f"/analyses/{aid}/share", headers=auth(s)).json()["token"] == share["token"]
    assert client.get(f"/analyses/{aid}", headers=auth(s)).json()["share_url"] == share["url"]

    anon = client.__class__(client.app)                   # no cookies, no token
    pub = anon.get(f"/public/reports/{share['token']}")
    assert pub.status_code == 200
    body = pub.json()
    assert body["site_name"] == "Secret reef" and body["predicted_class"]
    assert body["recording"]["hydrophone"] == "HydroMoth"
    text = pub.text
    for secret in ("anchored off the private pier", "-4.123", "119.654", "ana@example.org",
                   aid, "owner_id", "object_key", "uploads/"):
        assert secret not in text, f"public report leaks {secret!r}"

    png = anon.get(f"/public/reports/{share['token']}/spectrogram.png")
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    audio = anon.get(f"/public/reports/{share['token']}/audio").json()["url"]
    assert anon.get(audio.replace("http://testserver", "")).status_code == 200

    assert client.delete(f"/analyses/{aid}/share", headers=auth(s)).status_code == 204
    for suffix in ("", "/spectrogram.png", "/audio"):
        assert anon.get(f"/public/reports/{share['token']}{suffix}").status_code == 404
    assert client.get(f"/analyses/{aid}", headers=auth(s)).json()["share_url"] is None


def test_share_is_owner_only_and_tokens_are_unguessable(client, outbox, reef_wav):
    _, aid = _shared_analysis(client, reef_wav)
    other = signup(client, "other@example.org")
    assert client.post(f"/analyses/{aid}/share", headers=auth(other)).status_code == 404
    assert client.get("/public/reports/short").status_code == 404
    assert client.get("/public/reports/" + "x" * 32).status_code == 404


def test_deleting_analysis_kills_link(client, outbox, reef_wav):
    s, aid = _shared_analysis(client, reef_wav)
    token = client.post(f"/analyses/{aid}/share", headers=auth(s)).json()["token"]
    client.delete(f"/analyses/{aid}", headers=auth(s))
    assert client.get(f"/public/reports/{token}").status_code == 404
