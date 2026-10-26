"""The web wrapper must agree with the repo's own assessor (no re-aggregation)."""

from __future__ import annotations

import pytest

from app.ml import indicators as ind
from app.ml.inference import ModelRegistry, analyze
from app.ml.validation import sniff_format
from reef_ai.health_model.assessor import HeuristicBackend, ReefAssessor


def test_fast_matches_reef_assessor(reef_wav):
    res = analyze(reef_wav, "fast", ModelRegistry())
    ref = ReefAssessor(HeuristicBackend()).assess(reef_wav)
    assert res.health_score == pytest.approx(ref.health_score, abs=1e-9)
    assert res.predicted_class == ref.predicted_class
    assert res.probabilities == pytest.approx(ref.class_probabilities)
    assert res.indicators["boat_noise_fraction"] == pytest.approx(ref.boat_noise_fraction)


def test_progress_stages_in_order(reef_wav):
    stages: list[str] = []
    analyze(reef_wav, "fast", ModelRegistry(), stages.append)
    assert stages == ["segmenting", "extracting", "classifying"]


def test_indicator_aggregate_power_mean():
    rows: list[dict[str, float | None]] = [{"rms_dbfs": -20.0, "aci": 1.0},
                                           {"rms_dbfs": -40.0, "aci": 3.0}]
    out = ind.aggregate(rows)
    assert out["aci"] == 2.0
    assert out["rms_dbfs"] is not None and -23.1 < out["rms_dbfs"] < -22.9  # power mean, not -30


def test_domain_check_flags_uncalibrated_levels():
    """dBFS fed to a model trained on dB re 1 µPa must be flagged, not trusted."""
    import numpy as np
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    from app.ml.inference import domain_check

    class FakeEstimator:
        feature_names = ["SPL_LF", "ACI_HF"]
        _pipeline = Pipeline([("scaler", StandardScaler().fit(
            np.array([[133.0, 190.0], [137.0, 197.0], [141.0, 204.0]])))])

    inside = domain_check(FakeEstimator(), {"SPL_LF": 138.0, "ACI_HF": 199.0})
    assert inside is not None and inside["in_domain"] is True

    out = domain_check(FakeEstimator(), {"SPL_LF": -40.0, "ACI_HF": 199.0})
    assert out is not None and out["in_domain"] is False
    assert out["out_of_range"][0]["feature"] == "SPL_LF" and out["out_of_range"][0]["z"] < -40

    class NoScaler:
        feature_names = ["SPL_LF"]
        _pipeline = None

    assert domain_check(NoScaler(), {"SPL_LF": 1.0}) is None


@pytest.mark.parametrize("head,fmt", [
    (b"RIFF\x00\x00\x00\x00WAVE", "wav"),
    (b"fLaC\x00\x00\x00\x00\x00\x00\x00\x00", "flac"),
    (b"FORM\x00\x00\x00\x00AIFF", "aiff"),
    (b"ID3\x04\x00\x00\x00\x00\x00\x00\x00\x00", "mp3"),
    (b"\xff\xfb\x90\x00\x00\x00\x00\x00\x00\x00\x00\x00", "mp3"),
    (b"<html><body>", None),
])
def test_sniff_format(head, fmt):
    assert sniff_format(head) == fmt
