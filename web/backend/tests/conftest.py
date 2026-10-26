"""Backend test fixtures: SQLite + local storage + inline (eager) analyses.

Environment is set before ``app`` is imported because settings, the rate
limiter and the Celery app read it at import time.
"""

from __future__ import annotations

import os
import tempfile
import warnings
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marine-test-"))
os.environ.update({
    "ENV": "test",
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "STORAGE_BACKEND": "local",
    "LOCAL_STORAGE_DIR": str(_TMP / "storage"),
    "TASK_ALWAYS_EAGER": "true",
    "REFRESH_COOKIE_PATH": "/auth",
    "SMTP_HOST": "",
    "PUBLIC_API_BASE": "http://testserver",
})

import numpy as np  # noqa: E402
import pytest  # noqa: E402
import soundfile as sf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import models  # noqa: E402,F401
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.main import app  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
SEED_POOL = REPO_ROOT / "datasets" / "seed_pool"


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    yield


@pytest.fixture
def outbox(monkeypatch):
    sent: list[dict] = []
    monkeypatch.setattr("app.auth.email.send_email",
                        lambda to, subject, body: sent.append(
                            {"to": to, "subject": subject, "body": body}))
    return sent


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def signup(client: TestClient, email: str = "ana@example.org",
           password: str = "correct horse battery") -> dict:
    r = client.post("/auth/signup", json={"name": "Ana", "email": email,
                                          "password": password, "consent": True})
    assert r.status_code == 201, r.text
    return r.json()


def auth(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


@pytest.fixture(scope="session")
def reef_wav() -> Path:
    """A real seed-pool WAV when present; otherwise a labelled synthetic stand-in.

    Synthetic audio has no H./D./R. prefix (those are health labels here), and the
    tests using it assert structure only, never a scientific value.
    """
    real = sorted(SEED_POOL.glob("*.wav"))
    if real:
        return real[0]
    warnings.warn("seed_pool missing — using synthetic audio (structure tests only)")
    path = _TMP / "synthetic_noise_12s.wav"
    rng = np.random.default_rng(0)
    sf.write(path, (0.05 * rng.standard_normal(12 * 48_000)).astype(np.float32), 48_000)
    return path
