from __future__ import annotations

import io

import numpy as np
import pytest
import soundfile as sf

from tests.conftest import auth, signup

CLASSES = {"Degraded", "Restored", "Healthy"}


def _upload(client, session, path, filename=None) -> str:
    filename = filename or path.name
    data = path.read_bytes()
    p = client.post("/uploads/presign", headers=auth(session),
                    json={"filename": filename, "size_bytes": len(data)})
    assert p.status_code == 200, p.text
    body = p.json()
    r = client.post(body["upload_url"].replace("http://testserver", ""), data=body["fields"],
                    files={"file": (filename, io.BytesIO(data))})
    assert r.status_code == 204, r.text
    return body["object_key"]


def test_upload_and_analyse_end_to_end(client, outbox, reef_wav):
    s = signup(client)
    site = client.post("/sites", headers=auth(s), json={"name": "House reef"}).json()
    key = _upload(client, s, reef_wav)
    r = client.post("/analyses", headers=auth(s),
                    json={"object_key": key, "filename": reef_wav.name, "site_id": site["id"],
                          "model": "fast", "metadata": {"depth_m": 8}})
    assert r.status_code == 201, r.text

    a = client.get(f"/analyses/{r.json()['id']}", headers=auth(s)).json()
    assert a["status"] == "done", a["error"]
    assert a["predicted_class"] in CLASSES
    assert set(a["probabilities"]) == CLASSES
    assert 0 <= a["health_score"] <= 100
    assert a["validated"] is False                 # Fast = heuristic, never validated
    assert a["indicators"]["boat_noise_source"] == "lf_dominance_proxy"
    assert len(a["segments"]) >= 1 and a["segments"][0]["start_s"] == 0
    assert a["spectrogram_meta"]["duration_s"] > 5
    assert a["recording"]["depth_m"] == 8 and a["site_name"] == "House reef"

    png = client.get(f"/analyses/{a['id']}/spectrogram.png", headers=auth(s))
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    audio_url = client.get(f"/analyses/{a['id']}/audio", headers=auth(s)).json()["url"]
    assert client.get(audio_url.replace("http://testserver", "")).status_code == 200

    sites = client.get("/sites", headers=auth(s)).json()
    assert sites[0]["n_recordings"] == 1
    assert sites[0]["stats"]["fast"]["latest"] == a["health_score"]
    assert "full" not in sites[0]["stats"]

    assert client.delete(f"/analyses/{a['id']}", headers=auth(s)).status_code == 204
    assert client.get(f"/analyses/{a['id']}", headers=auth(s)).status_code == 404


def test_owner_isolation(client, outbox, reef_wav):
    a_user = signup(client, "a@example.org")
    key = _upload(client, a_user, reef_wav)
    aid = client.post("/analyses", headers=auth(a_user),
                      json={"object_key": key, "filename": reef_wav.name}).json()["id"]
    site = client.post("/sites", headers=auth(a_user), json={"name": "Reef A"}).json()

    b_user = signup(client, "b@example.org")
    for url in (f"/analyses/{aid}", f"/analyses/{aid}/spectrogram.png", f"/analyses/{aid}/audio"):
        assert client.get(url, headers=auth(b_user)).status_code == 404
    assert client.delete(f"/analyses/{aid}", headers=auth(b_user)).status_code == 404
    assert client.get("/analyses", headers=auth(b_user)).json()["total"] == 0
    assert client.get("/sites", headers=auth(b_user)).json() == []
    # B can neither analyse A's object nor attach to A's site.
    assert client.post("/analyses", headers=auth(b_user),
                       json={"object_key": key, "filename": reef_wav.name}).status_code == 404
    bkey = _upload(client, b_user, reef_wav)
    assert client.post("/analyses", headers=auth(b_user),
                       json={"object_key": bkey, "filename": reef_wav.name,
                             "site_id": site["id"]}).status_code == 404


def test_unverified_quota(client, outbox, reef_wav):
    s = signup(client)
    for _ in range(3):
        key = _upload(client, s, reef_wav)
        assert client.post("/analyses", headers=auth(s),
                           json={"object_key": key, "filename": reef_wav.name}).status_code == 201
    key = _upload(client, s, reef_wav)
    r = client.post("/analyses", headers=auth(s), json={"object_key": key, "filename": reef_wav.name})
    assert r.status_code == 403 and "Confirm your email" in r.json()["detail"]


def test_rejects_non_audio_and_short_audio(client, outbox, tmp_path):
    s = signup(client)
    fake = tmp_path / "notes.wav"
    fake.write_bytes(b"this is not audio at all" * 10)
    key = _upload(client, s, fake)
    aid = client.post("/analyses", headers=auth(s),
                      json={"object_key": key, "filename": "notes.wav"}).json()["id"]
    a = client.get(f"/analyses/{aid}", headers=auth(s)).json()
    assert a["status"] == "failed" and "look like an audio file" in a["error"]

    short = tmp_path / "short.wav"
    sf.write(short, np.zeros(3 * 16_000, dtype=np.float32), 16_000)
    key = _upload(client, s, short)
    aid = client.post("/analyses", headers=auth(s),
                      json={"object_key": key, "filename": "short.wav"}).json()["id"]
    a = client.get(f"/analyses/{aid}", headers=auth(s)).json()
    assert a["status"] == "failed" and "at least 5 s" in a["error"]


@pytest.mark.parametrize("name", ["data.txt", "clip.ogg", "noext"])
def test_presign_rejects_extension(client, outbox, name):
    s = signup(client)
    r = client.post("/uploads/presign", headers=auth(s), json={"filename": name, "size_bytes": 10})
    assert r.status_code == 422


def test_presign_rejects_oversize(client, outbox):
    s = signup(client)
    r = client.post("/uploads/presign", headers=auth(s),
                    json={"filename": "big.wav", "size_bytes": 600 * 1024 * 1024})
    assert r.status_code == 413


def test_models_endpoint(client):
    models = {m["id"]: m for m in client.get("/models").json()}
    assert models["fast"]["available"] is True and models["fast"]["validated"] is False
    assert "full" in models
