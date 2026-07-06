"""Rule-based decision policy (MVP).

Encodes conservative, defensible restoration rules:

* Target restoration playback at reefs that look **degraded/restoring** (low
  health score) — a healthy reef needs no acoustic enrichment.
* Do NOT play when **boat noise dominates** — playback would be masked and could
  add to anthropogenic disturbance.
* Respect **allowed hours** (e.g. dawn/dusk chorus windows) when configured.
* Respect a **cooldown** between playbacks.
* Deliberately run a fraction of eligible cycles as **silent controls** so that
  observed acoustic changes can be compared against no-playback baselines.
  Without controls, diel/tidal drift is indistinguishable from a playback effect.

Every branch records a human-readable ``reason`` for auditability.
"""

from __future__ import annotations

import random
from typing import Optional

from reef_ai.config import DecisionThresholds, PlaybackCaps
from reef_ai.decision_engine.base import Decision, DecisionContext


class RuleBasedPolicy:
    def __init__(
        self,
        thresholds: DecisionThresholds,
        caps: PlaybackCaps,
        rng: Optional[random.Random] = None,
    ) -> None:
        self.t = thresholds
        self.caps = caps
        self.rng = rng or random.Random()

    def _no_play(self, reason: str, is_control: bool = False) -> Decision:
        return Decision(
            should_play=False,
            is_control=is_control,
            category="",
            volume=0.0,
            duration_s=0.0,
            reason=reason,
        )

    def decide(self, ctx: DecisionContext) -> Decision:
        # 1. Cooldown — skip (not a scientific control, just spacing).
        if (
            ctx.seconds_since_last_playback is not None
            and ctx.seconds_since_last_playback < self.t.cooldown_s
        ):
            return self._no_play(
                f"cooldown active ({ctx.seconds_since_last_playback:.0f}s "
                f"< {self.t.cooldown_s:.0f}s)"
            )

        # 2. Allowed hours (if configured).
        if self.t.allowed_hours and ctx.hour not in self.t.allowed_hours:
            return self._no_play(f"outside allowed hours (hour={ctx.hour})")

        # 3. Boat noise / masking.
        if ctx.boat_noise_fraction > self.t.boat_noise_max:
            return self._no_play(
                f"boat-noise fraction {ctx.boat_noise_fraction:.2f} "
                f"> {self.t.boat_noise_max:.2f} (masking risk)"
            )

        # 4. Reef already healthy — no restoration playback needed.
        if ctx.health_score > self.t.health_score_max_for_playback:
            return self._no_play(
                f"health score {ctx.health_score:.0f} "
                f"> {self.t.health_score_max_for_playback:.0f} (no playback needed)"
            )

        # 5. Eligible — sometimes run a designed silent control.
        if self.rng.random() < self.t.control_fraction:
            return self._no_play(
                "designated silent control (no playback) for causal comparison",
                is_control=True,
            )

        # 6. Play. Simple category selection; refine as evidence accumulates.
        category = self._select_category(ctx)
        return Decision(
            should_play=True,
            is_control=False,
            category=category,
            volume=self.caps.default_volume,
            duration_s=self.caps.default_duration_s,
            reason=(
                f"eligible: health={ctx.health_score:.0f}, "
                f"boat={ctx.boat_noise_fraction:.2f}; play '{category}'"
            ),
        )

    @staticmethod
    def _select_category(ctx: DecisionContext) -> str:
        # Night hours -> night soundscape; otherwise healthy-reef reference.
        if ctx.hour >= 20 or ctx.hour < 5:
            return "Night Reef"
        if 5 <= ctx.hour < 9:
            return "Morning Reef"
        return "Healthy Reef"
