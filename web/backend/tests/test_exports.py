"""CSV and PDF exports.

PDF rendering needs Pango. Where it's missing (Windows without GTK) the API
must answer 503 with an explanation; where present (Docker, CI) it must return
a real PDF. The test accepts exactly those two outcomes. The HTML step of the
PDF runs everywhere and is checked for the honesty markers.
"""

from __future__ import annotations

import csv
import io

import pytest

from app.reports.pdf import render_html
from tests.conftest import auth, signup
from tests.test_analyses import _upload


@pytest.fixture
def done_analysis(client, outbox, reef_wav):
    s = signup(client)
    key = _upload(client, s, reef_wav)
    aid = client.post("/analyses", headers=auth(s),
                      json={"object_key": key, "filename": reef_wav.name}).json()["id"]
    return s, aid


def test_segments_csv(client, done_analysis):
    s, aid = done_analysis
    a = client.get(f"/analyses/{aid}", headers=auth(s)).json()
    r = client.get(f"/analyses/{aid}/segments.csv", headers=auth(s))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == len(a["segments"])
    first = rows[0]
    assert first["start_s"] == "0.00" and first["end_s"] == "5.00"
    assert first["predicted_class"] == a["segments"][0]["predicted_class"]
    assert abs(float(first["health_score"]) - a["segments"][0]["health_score"]) < 1e-3
    for col in ("p_healthy", "p_restored", "p_degraded", "aci", "lf_noise_dbfs", "model_version"):
        assert col in first
    assert first["validated"] == "false" and first["model"] == "fast"
    assert any(c.startswith("band_dbfs_") for c in first)


def test_exports_are_owner_only(client, done_analysis):
    _, aid = done_analysis
    other = signup(client, "other@example.org")
    assert client.get(f"/analyses/{aid}/segments.csv", headers=auth(other)).status_code == 404
    assert client.get(f"/analyses/{aid}/report.pdf", headers=auth(other)).status_code == 404


def test_report_pdf_or_clear_503(client, done_analysis):
    s, aid = done_analysis
    r = client.get(f"/analyses/{aid}/report.pdf", headers=auth(s))
    if r.status_code == 200:
        assert r.content[:5] == b"%PDF-" and r.headers["content-type"] == "application/pdf"
    else:
        assert r.status_code == 503 and "Pango" in r.json()["detail"]


def test_pdf_html_carries_honesty_markers(client, done_analysis):
    s, aid = done_analysis
    report = client.get(f"/analyses/{aid}", headers=auth(s)).json()
    html = render_html(report, b"\x89PNG fake", share_url=None)
    assert "Experimental estimate" in html and "not a validated health measurement" in html
    assert "Fast model · heuristic, not validated" in html
    assert "data:image/png;base64," in html

    report["model"] = "full"
    report["domain_check"] = {"in_domain": False, "out_of_range": [{"feature": "SPL_LF", "z": -51.7}]}
    html = render_html(report)
    assert "Outside the health model" in html and "SPL_LF is 52 SD" in html
