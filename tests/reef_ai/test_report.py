"""Honesty-guard tests: reports must be observations, never conclusions."""

from __future__ import annotations

import pytest

from reef_ai.experiments.report import (
    ConclusionLanguageError,
    assert_observation_only,
    build_report,
)


def test_guard_rejects_conclusion_language():
    with pytest.raises(ConclusionLanguageError):
        assert_observation_only("Great news: the reef recovered after playback.")
    with pytest.raises(ConclusionLanguageError):
        assert_observation_only("This proves playback restored the reef.")


def test_guard_allows_observations():
    text = "Fish acoustic activity increased by 32% relative to baseline."
    assert assert_observation_only(text) == text


def test_build_report_is_observation_only_and_flags_no_controls():
    responses = [
        {"metric": "fish_activity", "value_before": 1.0, "value_after": 1.32,
         "pct_change": 32.0, "effect_direction": "increase"},
        {"metric": "boat_noise_fraction", "value_before": 0.2, "value_after": 0.21,
         "pct_change": 5.0, "effect_direction": "increase"},
    ]
    report = build_report(
        {"is_control": 0, "playback_session_id": 7, "hypothesis": "test"},
        responses, have_controls=False,
    )
    # build_report runs the guard internally; also assert it explicitly.
    assert_observation_only(report)
    assert "PLAYBACK" in report            # a real playback cycle
    assert "CANNOT be" in report           # no-controls caveat present
    assert "recovered" not in report.lower()


def test_report_labels_skipped_cycle_correctly():
    # No playback + not a control => must NOT be labeled PLAYBACK.
    report = build_report(
        {"is_control": 0, "playback_session_id": None}, [], have_controls=False
    )
    assert "NO PLAYBACK (skipped" in report
    assert "Cycle type   : PLAYBACK" not in report
