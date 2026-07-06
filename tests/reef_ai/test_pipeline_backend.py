"""Opt-in validation of the VALIDATED pipeline backend end-to-end.

These tests load TensorFlow + SurfPerch and the trained checkpoints, so they are
marked ``slow`` (deselected by default; run with ``-m slow``) and skipped if the
checkpoints / SavedModel are absent. They prove the reef_ai orchestration layer
works with the real science core and that ``PipelineBackend`` adds no divergence.

    .\\.venv\\Scripts\\python.exe -m pytest tests\\reef_ai\\test_pipeline_backend.py -m slow -q
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pytest

from reefhealth.models.reefset_probe import DEFAULT_PROBE_PATH
from reefhealth.paths import CHECKPOINTS_DIR, SURFPERCH_SAVEDMODEL

_HEALTH_CKPT = CHECKPOINTS_DIR / "index_health_logistic_regression.pkl"
_REQS_PRESENT = (
    _HEALTH_CKPT.exists()
    and Path(DEFAULT_PROBE_PATH).exists()
    and SURFPERCH_SAVEDMODEL.exists()
)

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not _REQS_PRESENT, reason="pipeline checkpoints / SurfPerch SavedModel not present"
    ),
]

FISH_GROUPS = {
    "Growl", "Knock", "Grunt", "Scrape", "Whoop",
    "Raspberry", "Purr", "Laugh", "Croak", "Foghorn",
}


def _wav() -> str:
    matches = sorted(glob.glob("datasets/tutorial_sample_data/sample_data/H.*.wav"))
    if not matches:
        pytest.skip("no tutorial WAVs available")
    return matches[0]


@pytest.fixture(scope="module")
def backend():
    from reef_ai.health_model.assessor import PipelineBackend

    return PipelineBackend("logistic_regression")  # loads TF once for the module


def test_pipeline_estimate_is_validated_and_json_safe(backend):
    est = backend.assess(_wav())
    assert est.model_version.startswith("reefhealth-pipeline:")
    assert est.is_validated is True
    assert set(est.fish_activity.keys()) == FISH_GROUPS
    assert abs(sum(est.class_probabilities.values()) - 1.0) < 1e-3
    assert 0.0 <= est.health_score <= 100.0

    # DB payload must be JSON-serialisable with no leaked numpy scalars.
    payload = est.as_db_kwargs()
    json.dumps(payload)                          # raises if not serialisable
    assert not _numpy_leaks(payload), _numpy_leaks(payload)


def test_adapter_matches_core(backend):
    """The adapter must reproduce the validated core exactly (no divergence)."""
    from reefhealth.inference.pipeline import ReefHealthPipeline

    wav = _wav()
    est = backend.assess(wav)
    raw = ReefHealthPipeline.from_checkpoint(estimator_name="logistic_regression").run(wav)
    assert est.health_score == pytest.approx(raw.health_score, abs=1e-6)
    assert est.predicted_class == raw.predicted_class
    assert est.boat_noise_fraction == pytest.approx(raw.anthropogenic_fraction(), abs=1e-6)


def test_pipeline_full_cycle_persists(tmp_path):
    from reef_ai.config import PlatformConfig
    from reef_ai.experiments.report import assert_observation_only
    from reef_ai.station import build_station

    cfg = PlatformConfig(
        deployment_id="pipe-val",
        db_url=f"sqlite:///{(tmp_path / 'reef.db').as_posix()}",
        assessor_backend="pipeline",
    )
    st = build_station(cfg)
    out = st.runner.run_cycle(now_hour=12)

    assert out["validated_assessment"] is True
    assert out["model_version"].startswith("reefhealth-pipeline:")
    exp = st.repo.get_experiment(out["experiment_id"])
    assert exp is not None and len(exp["responses"]) == 5
    assert_observation_only(out["report"])
    # If the real assessment made the reef eligible, the playback path persisted.
    if out["played"]:
        assert len(st.repo.list_playback_sessions()) == 1
        assert "Cycle type   : PLAYBACK" in out["report"]


def _numpy_leaks(obj, path="payload"):
    leaks = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            leaks += _numpy_leaks(v, f"{path}[{k!r}]")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            leaks += _numpy_leaks(v, f"{path}[{i}]")
    elif isinstance(obj, np.generic):
        leaks.append((path, type(obj).__name__))
    return leaks
