"""Sites CRUD and monitoring trends.

Analyses are inserted directly as finished rows so Full-model trends can be
tested without TensorFlow. The point is the aggregation rules (per model, never
mixed; recording time preferred), not the models.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.db.models import Analysis, Recording
from app.db.session import get_sessionmaker
from tests.conftest import auth, signup


def _add_done(user_id: str, site_id: str | None, model: str, score: float, cls: str,
              recorded: datetime | None, aci: float = 200.0, in_domain: bool | None = None) -> str:
    db = get_sessionmaker()()
    rec = Recording(owner_id=user_id, site_id=site_id, object_key=f"uploads/{user_id}/x/r.wav",
                    filename=f"{model}-{score}.wav", recorded_at=recorded)
    db.add(rec)
    db.flush()
    a = Analysis(owner_id=user_id, recording_id=rec.id, model=model, status="done", stage="done",
                 health_score=score, predicted_class=cls,
                 probabilities={"Healthy": 0.5, "Restored": 0.3, "Degraded": 0.2},
                 indicators={"aci": aci, "boat_noise_source": "x"},
                 domain_check=None if in_domain is None else {"in_domain": in_domain})
    db.add(a)
    db.commit()
    aid = a.id
    db.close()
    return aid


def _d(y: int, m: int, d: int) -> datetime:
    return datetime(y, m, d, tzinfo=timezone.utc)


def test_site_crud_and_isolation(client, outbox):
    s = signup(client)
    site = client.post("/sites", headers=auth(s), json={"name": "North wall", "lat": -4.9, "lon": 119.3}).json()
    r = client.patch(f"/sites/{site['id']}", headers=auth(s), json={"name": "North wall (deep)", "lat": None})
    assert r.status_code == 200 and r.json()["name"] == "North wall (deep)" and r.json()["lat"] is None
    assert client.get(f"/sites/{site['id']}", headers=auth(s)).json()["lon"] == 119.3

    other = signup(client, "other@example.org")
    for method in ("get", "patch", "delete"):
        kwargs = {"json": {"name": "x"}} if method == "patch" else {}
        assert getattr(client, method)(f"/sites/{site['id']}", headers=auth(other), **kwargs).status_code == 404
    assert client.get(f"/sites/{site['id']}/trends", headers=auth(other)).status_code == 404


def test_delete_site_keeps_analyses(client, outbox):
    s = signup(client)
    me = client.get("/me", headers=auth(s)).json()
    site = client.post("/sites", headers=auth(s), json={"name": "Patch reef"}).json()
    aid = _add_done(me["id"], site["id"], "fast", 70, "Healthy", _d(2026, 1, 5))
    assert client.delete(f"/sites/{site['id']}", headers=auth(s)).status_code == 204
    a = client.get(f"/analyses/{aid}", headers=auth(s)).json()
    assert a["status"] == "done" and a["recording"]["site_id"] is None


def test_stats_and_trends_never_mix_models(client, outbox):
    s = signup(client)
    me = client.get("/me", headers=auth(s)).json()
    site = client.post("/sites", headers=auth(s), json={"name": "House reef"}).json()
    _add_done(me["id"], site["id"], "fast", 80, "Healthy", _d(2026, 1, 10), aci=230)
    _add_done(me["id"], site["id"], "fast", 60, "Restored", _d(2026, 3, 2), aci=210)
    _add_done(me["id"], site["id"], "fast", 40, "Degraded", None, aci=190)       # no recording time
    _add_done(me["id"], site["id"], "full", 50, "Restored", _d(2026, 2, 1), in_domain=False)

    stats = client.get(f"/sites/{site['id']}", headers=auth(s)).json()["stats"]
    assert stats["fast"]["n"] == 3 and stats["full"]["n"] == 1
    assert stats["fast"]["mean"] == 60 and stats["full"]["mean"] == 50

    fast = client.get(f"/sites/{site['id']}/trends?model=fast", headers=auth(s)).json()
    assert [p["value"] for p in fast["points"]][:2] == [80, 60]      # ordered by time
    assert {p["t_source"] for p in fast["points"]} == {"recorded_at", "created_at"}
    assert all(p["in_domain"] is None for p in fast["points"])

    full = client.get(f"/sites/{site['id']}/trends?model=full", headers=auth(s)).json()
    assert [p["value"] for p in full["points"]] == [50]
    assert full["points"][0]["in_domain"] is False

    jan = next(m for m in fast["monthly"] if m["month"] == "2026-01")
    assert jan == {"month": "2026-01", "Healthy": 1, "Restored": 0, "Degraded": 0}

    aci = client.get(f"/sites/{site['id']}/trends?model=fast&metric=aci", headers=auth(s)).json()
    assert sorted(p["value"] for p in aci["points"]) == [190, 210, 230]
    assert sum(m["Healthy"] + m["Restored"] + m["Degraded"] for m in aci["monthly"]) == 3

    ranged = client.get(f"/sites/{site['id']}/trends?model=fast&from=2026-02-01T00:00:00Z"
                        f"&to=2026-04-01T00:00:00Z", headers=auth(s)).json()
    assert [p["value"] for p in ranged["points"]] == [60]

    assert client.get(f"/sites/{site['id']}/trends?metric=password_hash",
                      headers=auth(s)).status_code == 422                  # allowlisted metrics only


def test_compare(client, outbox):
    s = signup(client)
    me = client.get("/me", headers=auth(s)).json()
    ids = []
    for i in range(5):
        site = client.post("/sites", headers=auth(s), json={"name": f"Reef {i}"}).json()
        _add_done(me["id"], site["id"], "fast", 50 + i, "Restored", _d(2026, 1, 1 + i))
        ids.append(site["id"])

    r = client.get(f"/sites/compare?ids={','.join(ids[:3])}", headers=auth(s)).json()
    assert [x["name"] for x in r["series"]] == ["Reef 0", "Reef 1", "Reef 2"]
    assert r["series"][2]["points"][0]["value"] == 52
    assert client.get(f"/sites/compare?ids={','.join(ids)}", headers=auth(s)).status_code == 422

    other = signup(client, "other@example.org")
    assert client.get(f"/sites/compare?ids={ids[0]}", headers=auth(other)).status_code == 404
