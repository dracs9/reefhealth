"""Acoustic calibration — digital level <-> sound pressure.

Nothing in the repo applies a hydrophone sensitivity or a preamp gain, so every
"SPL" the platform computes is really dBFS: device-relative, not comparable
across devices, sites or deployments. These helpers are the conversion chain.

They are deliberately *partial*: each returns ``None`` when any required
constant is missing. An uncalibrated station then reports dBFS and flags
``calibrated=False`` rather than emitting a fabricated dB re 1 uPa figure.

Capture chain (in)
------------------
A digital sample at ``dbfs`` corresponds to a voltage at the ADC input::

    V = full_scale_v * 10 ** (dbfs / 20)

Undo the analog preamp gain to get the voltage the hydrophone produced, then
apply the hydrophone sensitivity M (dB re 1 V/uPa, a negative number) to get
pressure in uPa::

    SPL = dbfs + 20*log10(full_scale_v) - system_gain_db - M

Projector chain (out)
---------------------
A single measurement anchors the projector: emitted SPL at 1 m for a reference
file played at a known digital gain. Because the output is linear in gain
(below the amplifier's clipping point), a target SPL maps back to a gain::

    gain = calibration_gain * 10 ** ((target_spl_db - calibration_spl_db) / 20)

The linearity assumption is why the reference measurement must be taken near
the operating level — see docs/CALIBRATION.md.
"""

from __future__ import annotations

import math
from typing import Optional

# Level treated as digital silence, so log10(0) never appears in a report.
SILENCE_FLOOR_DBFS: float = -200.0


def amplitude_to_dbfs(amplitude: float) -> float:
    """Convert a normalised amplitude (0..1) to dBFS, clamped at a finite floor."""
    if amplitude <= 0.0:
        return SILENCE_FLOOR_DBFS
    return max(SILENCE_FLOOR_DBFS, 20.0 * math.log10(amplitude))


def dbfs_to_spl(
    dbfs: float,
    sensitivity_db_re_1v_per_upa: Optional[float],
    system_gain_db: float = 0.0,
    full_scale_v: Optional[float] = None,
) -> Optional[float]:
    """Convert a digital level to dB re 1 uPa.

    Returns ``None`` if the hydrophone sensitivity or the ADC full-scale voltage
    is unknown — the caller must then report dBFS and mark the data uncalibrated.
    """
    if sensitivity_db_re_1v_per_upa is None or full_scale_v is None:
        return None
    if full_scale_v <= 0.0:
        return None
    if dbfs <= SILENCE_FLOOR_DBFS:
        return None
    return (
        dbfs
        + 20.0 * math.log10(full_scale_v)
        - float(system_gain_db)
        - float(sensitivity_db_re_1v_per_upa)
    )


def spl_cap_to_gain(
    max_spl_db: Optional[float],
    calibration_spl_db_at_1m: Optional[float],
    calibration_gain: float = 1.0,
) -> Optional[float]:
    """Convert a max-SPL safety cap into the digital gain that produces it.

    Returns ``None`` when the projector is uncalibrated or no SPL cap is set —
    the controller then falls back to the digital ``max_volume`` cap and records
    the session as uncalibrated, because a gain cap is not an acoustic cap.
    """
    if max_spl_db is None or calibration_spl_db_at_1m is None:
        return None
    if calibration_gain <= 0.0:
        return None
    gain = float(calibration_gain) * (10.0 ** ((max_spl_db - calibration_spl_db_at_1m) / 20.0))
    # A cap is a cap: never let the conversion authorise gain above unity.
    return max(0.0, min(1.0, gain))


def gain_to_spl(
    gain: float,
    calibration_spl_db_at_1m: Optional[float],
    calibration_gain: float = 1.0,
) -> Optional[float]:
    """Predicted emitted SPL at 1 m for a digital ``gain``, or None if uncalibrated."""
    if calibration_spl_db_at_1m is None or calibration_gain <= 0.0 or gain <= 0.0:
        return None
    return float(calibration_spl_db_at_1m) + 20.0 * math.log10(gain / float(calibration_gain))


def is_capture_calibrated(
    sensitivity_db_re_1v_per_upa: Optional[float],
    full_scale_v: Optional[float],
) -> bool:
    """True when a capture's digital levels can be expressed in dB re 1 uPa."""
    return sensitivity_db_re_1v_per_upa is not None and full_scale_v is not None
