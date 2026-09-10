"""Rule-based decision-policy branch tests (deterministic, no audio)."""

from __future__ import annotations

import random
from typing import Any

from reef_ai.config import DecisionThresholds, PlaybackCaps
from reef_ai.decision_engine.base import DecisionContext
from reef_ai.decision_engine.rule_based import RuleBasedPolicy


def _policy(control_fraction=0.0, **t):
    thresholds = DecisionThresholds(control_fraction=control_fraction, **t)
    # rng seeded so control draws are deterministic
    return RuleBasedPolicy(thresholds, PlaybackCaps(), rng=random.Random(0))


def _ctx(**kw) -> DecisionContext:
    base: dict[str, Any] = dict(
        health_score=40.0, boat_noise_fraction=0.1,
        fish_activity_total=1.0, hour=12, seconds_since_last_playback=None,
    )
    base.update(kw)
    return DecisionContext(**base)


def test_plays_when_degraded_and_quiet():
    d = _policy().decide(_ctx())
    assert d.should_play and not d.is_control
    assert d.category == "Healthy Reef"


def test_skips_when_reef_already_healthy():
    d = _policy().decide(_ctx(health_score=90.0))
    assert not d.should_play and not d.is_control
    assert "no playback needed" in d.reason


def test_skips_when_boat_noise_high():
    d = _policy().decide(_ctx(boat_noise_fraction=0.9))
    assert not d.should_play
    assert "masking" in d.reason


def test_respects_cooldown():
    d = _policy(cooldown_s=1800).decide(_ctx(seconds_since_last_playback=60.0))
    assert not d.should_play
    assert "cooldown" in d.reason


def test_silent_control_when_forced():
    # control_fraction=1.0 => every eligible cycle becomes a designed control
    d = _policy(control_fraction=1.0).decide(_ctx())
    assert not d.should_play and d.is_control
    assert "control" in d.reason.lower()


def test_night_category():
    d = _policy().decide(_ctx(hour=23))
    assert d.should_play and d.category == "Night Reef"
