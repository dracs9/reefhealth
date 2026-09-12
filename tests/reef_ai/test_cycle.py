"""End-to-end experiment-cycle test on real audio with the heuristic backend.

Uses a temp SQLite DB and the TF-free HeuristicBackend so it runs fast and
deterministically in CI without loading SurfPerch/TensorFlow.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from reef_ai.config import PlatformConfig
from reef_ai.experiments.report import assert_observation_only
from reef_ai.hardware.interfaces import PlaybackHandle
from reef_ai.station import build_station

EXPECTED_METRICS = {
    "fish_activity",
    "shrimp_activity_proxy",
    "boat_noise_fraction",
    "acoustic_richness",
    "health_score",
}


def _cfg(tmp_path, audio_pool) -> PlatformConfig:
    return PlatformConfig(
        deployment_id="test-dep",
        db_url=f"sqlite:///{(tmp_path / 'reef.db').as_posix()}",
        assessor_backend="heuristic",
        # Explicit, so the suite does not depend on the 1.5 GB gitignored
        # tutorial dataset being present (see conftest.audio_pool).
        capture_pool_dir=audio_pool,
    )


def test_run_cycle_persists_experiment_and_responses(tmp_path, audio_pool):
    st = build_station(_cfg(tmp_path, audio_pool))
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


def test_baseline_and_post_are_distinct_recordings(tmp_path, audio_pool):
    st = build_station(_cfg(tmp_path, audio_pool))
    out = st.runner.run_cycle(now_hour=12)
    # MockHydrophone serves different real WAVs -> honest variation, not a
    # fabricated recovery.
    assert out["baseline_recording_id"] != out["post_recording_id"]


def test_playback_path_persists_session(tmp_path, audio_pool):
    cfg = _cfg(tmp_path, audio_pool)
    cfg.thresholds.health_score_max_for_playback = 100.0   # always eligible
    cfg.thresholds.control_fraction = 0.0                  # never a control
    st = build_station(cfg)
    out = st.runner.run_cycle(now_hour=12)
    assert out["played"] is True
    assert out["sound"] is not None
    assert len(st.repo.list_playback_sessions()) == 1
    assert "Cycle type   : PLAYBACK" in out["report"]


def test_control_path_marks_control(tmp_path, audio_pool):
    cfg = _cfg(tmp_path, audio_pool)
    cfg.thresholds.health_score_max_for_playback = 100.0
    cfg.thresholds.control_fraction = 1.0                  # always a silent control
    st = build_station(cfg)
    out = st.runner.run_cycle(now_hour=12)
    assert out["played"] is False and out["is_control"] is True
    assert len(st.repo.list_playback_sessions()) == 0
    assert "SILENT CONTROL" in out["report"]


def test_health_estimate_is_persisted(tmp_path, audio_pool):
    st = build_station(_cfg(tmp_path, audio_pool))
    st.runner.run_cycle(now_hour=12)
    latest = st.repo.latest_health(st.deployment_id)
    assert latest is not None
    assert 0.0 <= latest["health_score"] <= 100.0
    assert latest["model_version"].startswith("heuristic")


# --- playback / post-capture synchronisation -------------------------------
# Regression guard for the bug in docs/HARDWARE_READINESS.md section 2: with a
# non-blocking speaker driver, run_cycle used to start the "post" capture while
# the projector was still playing, so the station recorded its own stimulus and
# scored it as a reef response.


class _RecordingHydrophone:
    """Wraps a hydrophone and timestamps every capture."""

    def __init__(self, inner):
        self.inner = inner
        self.capture_times: list[datetime] = []

    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        self.capture_times.append(datetime.now(timezone.utc))
        return self.inner.capture(seconds, sample_rate)

    def last_capture(self):
        return self.inner.last_capture()


class _NonBlockingProjector:
    """A speaker that really emits: play() returns before emission finishes."""

    emits_sound = True

    def __init__(self, emit_s: float = 0.4):
        self.emit_s = emit_s
        self.stopped = 0
        self._ends_at: datetime | None = None

    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        started = datetime.now(timezone.utc)
        self._ends_at = started + timedelta(seconds=self.emit_s)
        return PlaybackHandle(
            sound_path=Path(sound_path),
            volume=volume,
            duration_s=duration_s,
            started_at=started,
            ended_at=self._ends_at,       # predicted, not observed
            requested_duration_s=duration_s,
            measured=False,
        )

    def wait(self, timeout=None) -> None:
        while self.is_playing():
            time.sleep(0.01)

    def is_playing(self) -> bool:
        return self._ends_at is not None and datetime.now(timezone.utc) < self._ends_at

    def stop(self) -> None:
        self.stopped += 1
        self._ends_at = None


def _playback_cfg(tmp_path, audio_pool, settle_s: float) -> PlatformConfig:
    cfg = _cfg(tmp_path, audio_pool)
    cfg.thresholds.health_score_max_for_playback = 100.0   # always eligible
    cfg.thresholds.control_fraction = 0.0                  # never a control
    cfg.hardware.settle_s = settle_s
    return cfg


def test_post_capture_waits_for_playback_and_settle(tmp_path, audio_pool):
    settle_s = 0.3
    speaker = _NonBlockingProjector(emit_s=0.4)
    cfg = _playback_cfg(tmp_path, audio_pool, settle_s)
    st = build_station(cfg, speaker=speaker)
    st.recorder.hydrophone = _RecordingHydrophone(st.recorder.hydrophone)

    out = st.runner.run_cycle(now_hour=12)
    assert out["played"] is True

    session = st.repo.list_playback_sessions()[0]
    post_started = st.recorder.hydrophone.capture_times[1]
    playback_end = session["ended_at"]
    if playback_end.tzinfo is None:
        playback_end = playback_end.replace(tzinfo=timezone.utc)

    gap = (post_started - playback_end).total_seconds()
    assert gap >= settle_s, (
        f"post capture began {gap:.3f}s after playback ended; it must wait out "
        f"emission plus the {settle_s}s settle delay, or it records the stimulus"
    )


def test_simulation_does_not_pay_the_settle_delay(tmp_path, audio_pool):
    # The mock emits nothing, so there is nothing to wait for and no reason to
    # slow every simulated cycle down by settle_s.
    cfg = _playback_cfg(tmp_path, audio_pool, settle_s=5.0)
    st = build_station(cfg)

    started = time.monotonic()
    out = st.runner.run_cycle(now_hour=12)
    elapsed = time.monotonic() - started

    assert out["played"] is True
    assert elapsed < 5.0


def test_playback_session_records_whether_end_time_was_measured(tmp_path, audio_pool):
    st = build_station(_playback_cfg(tmp_path, audio_pool, settle_s=0.0))
    st.runner.run_cycle(now_hour=12)

    session = st.repo.list_playback_sessions()[0]
    # MockSpeaker predicts its end time and is uncalibrated; both must be
    # recorded as such rather than left to look like measurements.
    assert session["measured"] == 0
    assert session["calibrated"] == 0
    assert session["spl_db"] is None
    assert session["requested_duration_s"] == session["duration_s"]


def test_cycle_failure_stops_the_speaker(tmp_path, audio_pool, monkeypatch):
    """A crash after playback must not leave the projector driving."""
    speaker = _NonBlockingProjector(emit_s=0.05)
    st = build_station(_playback_cfg(tmp_path, audio_pool, settle_s=0.0), speaker=speaker)

    # Fail on the SECOND assessment, i.e. after the stimulus has been emitted —
    # the case where a still-driving amplifier would be left behind.
    real_assess = st.runner.assessor.assess
    calls = {"n": 0}

    def _boom_after_playback(path):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("disk full")
        return real_assess(path)

    monkeypatch.setattr(st.runner.assessor, "assess", _boom_after_playback)

    with pytest.raises(RuntimeError):
        st.runner.run_cycle(now_hour=12)
    assert speaker.stopped >= 1


def test_capture_provenance_is_persisted(tmp_path, audio_pool):
    st = build_station(_cfg(tmp_path, audio_pool))
    out = st.runner.run_cycle(now_hour=12)

    rec = st.repo.get_recording(out["baseline_recording_id"])
    assert rec is not None
    assert rec["device"], "the driver that produced the audio must be recorded"
    # The mock is uncalibrated, so no sound-pressure level may be claimed.
    assert rec["calibrated"] == 0
    assert rec["spl_db_re_1upa"] is None
    assert rec["clipped_fraction"] == 0.0
