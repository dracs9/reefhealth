"""End-to-end experiment-cycle test on real audio with the heuristic backend.

Uses a temp SQLite DB and the TF-free HeuristicBackend so it runs fast and
deterministically in CI without loading SurfPerch/TensorFlow.
"""

from __future__ import annotations

from reef_ai.config import PlatformConfig
from reef_ai.experiments.report import assert_observation_only
from reef_ai.station import build_station

EXPECTED_METRICS = {
    "fish_activity",
    "shrimp_activity_proxy",
    "boat_noise_fraction",
    "acoustic_richness",
    "health_score",
}


def _cfg(tmp_path) -> PlatformConfig:
    return PlatformConfig(
        deployment_id="test-dep",
        db_url=f"sqlite:///{(tmp_path / 'reef.db').as_posix()}",
        assessor_backend="heuristic",
    )


def test_run_cycle_persists_experiment_and_responses(tmp_path):
    st = build_station(_cfg(tmp_path))
    assert st.library.count() > 0                 # sounds were seeded

    out = st.runner.run_cycle(now_hour=12)

    assert out["experiment_id"] > 0
    assert out["validated_assessment"] is False   # heuristic backend
    metrics = {r["metric"] for r in out["responses"]}
    assert metrics == EXPECTED_METRICS

    # Persistence: experiment + exactly 5 responses stored and retrievable.
    exp = st.repo.get_experiment(out["experiment_id"])
    assert exp is not None
    assert len(exp["responses"]) == len(EXPECTED_METRICS)
    assert exp["baseline_recording_id"] and exp["post_recording_id"]

    # Report is observation-only.
    assert_observation_only(out["report"])
    assert "OBSERVATIONS" in out["report"]


def test_baseline_and_post_are_distinct_recordings(tmp_path):
    st = build_station(_cfg(tmp_path))
    out = st.runner.run_cycle(now_hour=12)
    # MockHydrophone serves different real WAVs -> honest variation, not a
    # fabricated recovery.
    assert out["baseline_recording_id"] != out["post_recording_id"]


def test_playback_path_persists_session(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.thresholds.health_score_max_for_playback = 100.0   # always eligible
    cfg.thresholds.control_fraction = 0.0                  # never a control
    st = build_station(cfg)
    out = st.runner.run_cycle(now_hour=12)
    assert out["played"] is True
    assert out["sound"] is not None
    assert len(st.repo.list_playback_sessions()) == 1
    assert "Cycle type   : PLAYBACK" in out["report"]


def test_control_path_marks_control(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.thresholds.health_score_max_for_playback = 100.0
    cfg.thresholds.control_fraction = 1.0                  # always a silent control
    st = build_station(cfg)
    out = st.runner.run_cycle(now_hour=12)
    assert out["played"] is False and out["is_control"] is True
    assert len(st.repo.list_playback_sessions()) == 0
    assert "SILENT CONTROL" in out["report"]


def test_health_estimate_is_persisted(tmp_path):
    st = build_station(_cfg(tmp_path))
    st.runner.run_cycle(now_hour=12)
    latest = st.repo.latest_health(st.deployment_id)
    assert latest is not None
    assert 0.0 <= latest["health_score"] <= 100.0
    assert latest["model_version"].startswith("heuristic")
