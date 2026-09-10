"""Calibration chain: dBFS <-> dB re 1 uPa, and SPL cap -> digital gain.

The property that matters most here is the *partial* one: with a constant
missing, every function returns None. That is what keeps an uncalibrated
station reporting dBFS instead of inventing a sound-pressure figure.
"""

from __future__ import annotations

import pytest

from reef_ai.hardware.calibration import (
    SILENCE_FLOOR_DBFS,
    amplitude_to_dbfs,
    dbfs_to_spl,
    gain_to_spl,
    is_capture_calibrated,
    spl_cap_to_gain,
)


# --- amplitude -> dBFS -----------------------------------------------------
def test_amplitude_to_dbfs_known_values():
    assert amplitude_to_dbfs(1.0) == pytest.approx(0.0)
    assert amplitude_to_dbfs(0.5) == pytest.approx(-6.02, abs=0.01)
    assert amplitude_to_dbfs(0.1) == pytest.approx(-20.0, abs=0.01)


def test_amplitude_to_dbfs_handles_digital_silence():
    # Must not raise or return -inf: these numbers end up in reports and JSON.
    assert amplitude_to_dbfs(0.0) == SILENCE_FLOOR_DBFS
    assert amplitude_to_dbfs(-1.0) == SILENCE_FLOOR_DBFS


# --- capture chain ---------------------------------------------------------
def test_dbfs_to_spl_known_value():
    # Full scale 1 V, no preamp gain, M = -180 dB re 1 V/uPa.
    # 0 dBFS -> 1 V -> 10^(180/20) uPa -> 180 dB re 1 uPa.
    assert dbfs_to_spl(0.0, -180.0, 0.0, 1.0) == pytest.approx(180.0)
    # 20 dB of preamp gain means the same digital level came from 20 dB less
    # acoustic pressure.
    assert dbfs_to_spl(0.0, -180.0, 20.0, 1.0) == pytest.approx(160.0)
    # A 6 dB quieter digital level is 6 dB quieter acoustically.
    assert dbfs_to_spl(-6.0, -180.0, 0.0, 1.0) == pytest.approx(174.0)


@pytest.mark.parametrize(
    "sensitivity, full_scale",
    [(None, 1.0), (-180.0, None), (None, None)],
)
def test_dbfs_to_spl_is_none_without_constants(sensitivity, full_scale):
    assert dbfs_to_spl(-20.0, sensitivity, 0.0, full_scale) is None


def test_dbfs_to_spl_rejects_nonsense_full_scale():
    assert dbfs_to_spl(-20.0, -180.0, 0.0, 0.0) is None


def test_dbfs_to_spl_none_at_digital_silence():
    # Silence has no meaningful sound-pressure level to report.
    assert dbfs_to_spl(SILENCE_FLOOR_DBFS, -180.0, 0.0, 1.0) is None


def test_is_capture_calibrated():
    assert is_capture_calibrated(-180.0, 1.0) is True
    assert is_capture_calibrated(None, 1.0) is False
    assert is_capture_calibrated(-180.0, None) is False


# --- projector chain -------------------------------------------------------
def test_spl_cap_to_gain_known_value():
    # Reference: gain 1.0 emits 170 dB. A 164 dB cap is 6 dB down -> gain 0.5.
    assert spl_cap_to_gain(164.0, 170.0, 1.0) == pytest.approx(0.501, abs=0.002)
    # A cap at the reference level is the reference gain.
    assert spl_cap_to_gain(170.0, 170.0, 1.0) == pytest.approx(1.0)


def test_spl_cap_to_gain_never_exceeds_unity():
    # A cap above what the projector can produce must not authorise gain > 1.
    assert spl_cap_to_gain(200.0, 170.0, 1.0) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "max_spl, reference",
    [(None, 170.0), (164.0, None), (None, None)],
)
def test_spl_cap_to_gain_is_none_without_constants(max_spl, reference):
    assert spl_cap_to_gain(max_spl, reference, 1.0) is None


def test_gain_to_spl_roundtrips_with_the_cap():
    gain = spl_cap_to_gain(164.0, 170.0, 1.0)
    assert gain is not None
    assert gain_to_spl(gain, 170.0, 1.0) == pytest.approx(164.0, abs=0.05)


def test_gain_to_spl_is_none_when_uncalibrated():
    assert gain_to_spl(0.5, None, 1.0) is None
    assert gain_to_spl(0.0, 170.0, 1.0) is None
