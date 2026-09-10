"""ExperimentRunner — the closed-loop vertical slice.

One ``run_cycle`` performs a complete before/during/after experiment:

    baseline capture -> assess -> decide -> [play | silent control]
        -> wait for emission to stop -> settle -> post capture -> assess
        -> compute per-metric responses
        -> persist Experiment + Responses -> build observation-only report

Everything is persisted, so the accumulated ``experiments`` + ``responses``
tables are exactly the dataset a future contextual-bandit / RL policy will learn
from — no schema change needed to swap the decision engine.

The wait between playback and the post capture is load-bearing on real
hardware. Speaker drivers may return before emission finishes, so without it the
"post" recording captures the station's own stimulus and scores it as a reef
response — which would invalidate every before/after comparison the platform
produces (docs/HARDWARE_READINESS.md section 2).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Optional

from reef_ai.hardware.interfaces import PlaybackHandle

from reef_ai.decision_engine.base import DecisionContext, DecisionPolicy
from reef_ai.experiments.report import build_report
from reef_ai.health_model.assessor import HealthEstimate, ReefAssessor
from reef_ai.monitoring.recorder import Recorder
from reef_ai.playback.controller import PlaybackController, PlaybackParams
from reef_ai.playback.library import SoundLibrary
from reef_ai.db.repository import Repository

HYPOTHESIS = (
    "Playback of healthy-reef soundscapes may increase fish acoustic activity "
    "relative to baseline; effects are assessed against silent control cycles."
)

_EPS = 1e-9


def _response_row(metric: str, before: float, after: float) -> dict[str, Any]:
    delta = float(after) - float(before)
    if abs(before) > _EPS:
        pct = 100.0 * delta / abs(before)
    else:
        pct = None
    if delta > _EPS:
        direction = "increase"
    elif delta < -_EPS:
        direction = "decrease"
    else:
        direction = "no_change"
    return {
        "metric": metric,
        "value_before": float(before),
        "value_after": float(after),
        "delta": delta,
        "pct_change": pct,
        "effect_direction": direction,
    }


def _metrics(est: HealthEstimate) -> dict[str, float]:
    """Extract the comparable scalar metrics from a HealthEstimate."""
    return {
        "fish_activity": est.total_fish_activity(),
        "shrimp_activity_proxy": float(est.shrimp_activity),
        "boat_noise_fraction": float(est.boat_noise_fraction),
        "acoustic_richness": float(est.acoustic_richness),
        "health_score": float(est.health_score),
    }


class ExperimentRunner:
    def __init__(
        self,
        repo: Repository,
        deployment_id: int,
        recorder: Recorder,
        assessor: ReefAssessor,
        policy: DecisionPolicy,
        controller: PlaybackController,
        library: SoundLibrary,
        baseline_seconds: float = 60.0,
        post_seconds: float = 60.0,
        settle_s: float = 2.0,
    ) -> None:
        self.repo = repo
        self.deployment_id = deployment_id
        self.recorder = recorder
        self.assessor = assessor
        self.policy = policy
        self.controller = controller
        self.library = library
        self.baseline_seconds = baseline_seconds
        self.post_seconds = post_seconds
        # Quiet gap between the end of emission and the post capture, so
        # reverberation and the amplifier's power-down transient are not
        # recorded as reef sound.
        self.settle_s = settle_s

    def run_cycle(self, now_hour: Optional[int] = None) -> dict[str, Any]:
        started_at = datetime.now(timezone.utc)
        hour = now_hour if now_hour is not None else started_at.astimezone().hour

        # --- 1. Baseline capture + assessment ----------------------------
        baseline = self.recorder.record(
            self.baseline_seconds, mode="scheduled",
            trigger_reason="experiment_baseline",
        )
        base_est = self.assessor.assess(baseline.path)
        self.repo.add_health_estimate(baseline.recording_id, base_est.as_db_kwargs())

        # --- 2. Decide ---------------------------------------------------
        last_pb = self.repo.last_playback_at(self.deployment_id)
        secs_since = (
            (started_at - _aware(last_pb)).total_seconds() if last_pb else None
        )
        ctx = DecisionContext(
            health_score=base_est.health_score,
            boat_noise_fraction=base_est.boat_noise_fraction,
            fish_activity_total=base_est.total_fish_activity(),
            hour=hour,
            seconds_since_last_playback=secs_since,
        )
        decision = self.policy.decide(ctx)

        # --- 3. Playback (or silent control) -----------------------------
        playback_session_id: Optional[int] = None
        chosen_sound: Optional[dict[str, Any]] = None
        clamped = False
        try:
            if decision.should_play:
                chosen_sound = self.library.select(category=decision.category)
                if chosen_sound is None:
                    decision.should_play = False
                    decision.reason += " | ABORTED: sound library empty"
                else:
                    result = self.controller.play(
                        deployment_id=self.deployment_id,
                        sound=chosen_sound,
                        params=PlaybackParams(
                            volume=decision.volume,
                            duration_s=decision.duration_s,
                            freq_band=decision.category,
                            reason=decision.reason,
                        ),
                    )
                    playback_session_id = result.session_id
                    clamped = result.clamped
                    # Must complete before the post capture starts.
                    self._await_playback(result.handle)

            # --- 4. Post capture + assessment ----------------------------
            post = self.recorder.record(
                self.post_seconds, mode="scheduled",
                trigger_reason="experiment_post",
            )
            post_est = self.assessor.assess(post.path)
            self.repo.add_health_estimate(post.recording_id, post_est.as_db_kwargs())
        except Exception:
            # Never leave a projector driving at live animals because the cycle
            # failed. (Recording the aborted cycle as an experiment row is
            # separate work — see HARDWARE_READINESS.md section 6.)
            self.controller.stop()
            raise

        # --- 5. Responses (per metric) -----------------------------------
        before = _metrics(base_est)
        after = _metrics(post_est)
        responses = [_response_row(m, before[m], after[m]) for m in before]

        # --- 6. Persist experiment + responses ---------------------------
        experiment_id = self.repo.add_experiment(
            deployment_id=self.deployment_id,
            playback_session_id=playback_session_id,
            baseline_recording_id=baseline.recording_id,
            post_recording_id=post.recording_id,
            is_control=1 if (decision.is_control and not decision.should_play) else 0,
            hypothesis=HYPOTHESIS,
            started_at=started_at,
            ended_at=datetime.now(timezone.utc),
        )
        self.repo.add_responses(experiment_id, responses)

        # --- 7. Observation-only report ----------------------------------
        have_controls = any(
            e.get("is_control") for e in self.repo.list_experiments(limit=1000)
        )
        exp_row = {
            "is_control": 1 if (decision.is_control and not decision.should_play) else 0,
            "playback_session_id": playback_session_id,
            "hypothesis": HYPOTHESIS,
        }
        report = build_report(exp_row, responses, have_controls=have_controls)

        return {
            "experiment_id": experiment_id,
            "played": decision.should_play,
            "is_control": bool(decision.is_control and not decision.should_play),
            "decision_reason": decision.reason,
            "sound": chosen_sound["name"] if chosen_sound else None,
            "volume_clamped": clamped,
            "baseline_recording_id": baseline.recording_id,
            "post_recording_id": post.recording_id,
            "model_version": base_est.model_version,
            "validated_assessment": base_est.is_validated,
            "responses": responses,
            "report": report,
        }

    # -- playback synchronisation -----------------------------------------
    def _await_playback(self, handle: PlaybackHandle) -> datetime:
        """Block until emission has stopped, then let the water settle.

        Three cases, in order of trustworthiness:

        1. The driver emits nothing (simulation) — nothing to wait for, and a
           settle delay would only slow the loop down.
        2. The driver offers ``wait()`` — trust it. A blocking driver has
           already returned after its stream drained; a non-blocking one blocks
           here.
        3. Neither — fall back to sleeping out the handle's *predicted* window.
           This is the weakest case: ``ended_at`` was never observed.

        Returns the time emission actually stopped (before the settle delay).
        """
        if not self._emits_sound():
            return datetime.now(timezone.utc)

        if self.controller.can_wait:
            self.controller.wait()
        elif not handle.measured:
            remaining = (
                _aware(handle.ended_at) - datetime.now(timezone.utc)
            ).total_seconds()
            if remaining > 0:
                time.sleep(remaining)

        ended = datetime.now(timezone.utc)
        if self.settle_s > 0:
            time.sleep(self.settle_s)
        return ended

    def _emits_sound(self) -> bool:
        """False for drivers that produce no acoustic output (the mock)."""
        return bool(getattr(self.controller.speaker, "emits_sound", True))


def _aware(dt: datetime) -> datetime:
    """Treat naive DB timestamps as UTC so subtraction never crashes."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
