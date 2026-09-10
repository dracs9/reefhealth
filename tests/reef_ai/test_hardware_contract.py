"""Driver conformance suite — mock and real drivers must both pass this.

The orchestration layer talks to hardware only through the Protocols in
``reef_ai.hardware.interfaces``, so a driver that satisfies the Protocol but
lies about what it did (invents a sensor value, predicts an end time it never
observed, reports a clean capture it never checked) breaks the science without
breaking any type check.

These are the behavioural guarantees the rest of the platform relies on. Mock
drivers run by default. Real drivers are marked ``hardware`` and are deselected
unless you run on the station itself::

    python -m pytest tests/reef_ai -m hardware -q
    REEF_AI_HW_CONFIG=configs/station_pi.yaml python -m pytest tests/reef_ai -m hardware -q
"""

from __future__ import annotations

import math
import os
from datetime import timezone
from pathlib import Path

import pytest

from reef_ai.config import DEFAULT_CAPTURE_POOL_DIR, PlatformConfig
from reef_ai.hardware.interfaces import (
    CaptureMeta,
    EnvReading,
    Hydrophone,
    SensorArray,
    Speaker,
)
from reef_ai.hardware.mock import MockHydrophone, MockSensorArray, MockSpeaker
from reef_ai.hardware.registry import build_hydrophone, build_sensors, build_speaker

# Real-hardware runs are opt-in and configured by env var so this file needs no
# edits to point at a different rig.
HW_CONFIG = os.environ.get("REEF_AI_HW_CONFIG", "configs/station_pi.yaml")

_hardware = pytest.mark.hardware


def _hw_cfg() -> PlatformConfig:
    path = Path(HW_CONFIG)
    if not path.exists():
        pytest.skip(f"hardware config {path} not found")
    return PlatformConfig.load(path)


def _finite_or_none(value) -> bool:
    return value is None or (isinstance(value, float) and math.isfinite(value))


# --- fixtures --------------------------------------------------------------
@pytest.fixture
def mock_hydrophone() -> Hydrophone:
    return MockHydrophone(DEFAULT_CAPTURE_POOL_DIR, seed=7)


@pytest.fixture
def real_hydrophone() -> Hydrophone:
    return build_hydrophone(_hw_cfg())


@pytest.fixture
def mock_sensors() -> SensorArray:
    return MockSensorArray(seed=7)


@pytest.fixture
def real_sensors() -> SensorArray:
    return build_sensors(_hw_cfg())


# --- shared contract bodies ------------------------------------------------
def assert_hydrophone_contract(drv: Hydrophone, seconds: float, rate: int, honours_request: bool):
    assert isinstance(drv, Hydrophone)

    path = Path(drv.capture(seconds, rate))
    assert path.exists(), "capture() must return a path to a file that exists"

    import soundfile as sf

    info = sf.info(str(path))
    assert info.frames > 0, "capture must contain audio"

    if honours_request:
        # A real driver must record what was asked for; downstream segmenting
        # and every acoustic index assume the requested rate.
        assert info.samplerate == rate
        assert info.frames / info.samplerate == pytest.approx(seconds, abs=0.25)

    meta = drv.last_capture()
    assert isinstance(meta, CaptureMeta)
    assert isinstance(meta.calibrated, bool)
    # Uncalibrated capture must NOT carry a sound-pressure number.
    if not meta.calibrated:
        assert meta.spl_db_re_1upa is None
    for value in (meta.peak_dbfs, meta.rms_dbfs, meta.clipped_fraction):
        assert isinstance(value, float) and math.isfinite(value)
    assert 0.0 <= meta.clipped_fraction <= 1.0
    assert meta.dropped_frames >= 0
    return path, meta


def assert_speaker_contract(drv: Speaker, sound_path: Path, duration_s: float):
    assert isinstance(drv, Speaker)

    handle = drv.play(sound_path, volume=0.2, duration_s=duration_s)
    drv.wait()

    assert handle.ended_at >= handle.started_at
    assert handle.started_at.tzinfo is not None
    assert handle.ended_at.tzinfo is not None
    assert handle.requested_duration_s == pytest.approx(duration_s)
    assert isinstance(handle.measured, bool)

    if handle.measured:
        # An observed end time must actually cover the requested window.
        emitted = (handle.ended_at - handle.started_at).total_seconds()
        assert emitted >= duration_s * 0.75

    assert drv.is_playing() is False, "wait() must not return while still emitting"
    drv.stop()
    drv.stop()  # idempotent
    return handle


def assert_sensor_contract(drv: SensorArray):
    assert isinstance(drv, SensorArray)

    reading = drv.read()
    assert isinstance(reading, EnvReading)
    assert reading.sensor_ts.tzinfo is not None, "sensor_ts must be timezone-aware"
    assert reading.sensor_ts.utcoffset() == timezone.utc.utcoffset(None)

    # Every field is either a real number or None — never NaN, and never a
    # placeholder standing in for a sensor that is not present.
    for name in ("temperature_c", "depth_m", "gps_lat", "gps_lon", "battery_v"):
        assert _finite_or_none(getattr(reading, name)), f"{name} must be finite or None"

    assert set(reading.as_db_kwargs()) == {
        "temperature_c", "depth_m", "gps_lat", "gps_lon", "battery_v", "sensor_ts",
    }
    return reading


# --- mock drivers ----------------------------------------------------------
def test_mock_hydrophone_contract(mock_hydrophone):
    # The mock serves whole pooled files, so it cannot honour the request.
    assert_hydrophone_contract(mock_hydrophone, 2.0, 16000, honours_request=False)


def test_mock_speaker_contract(tmp_path):
    sound = sorted(DEFAULT_CAPTURE_POOL_DIR.glob("*.wav"))[0]
    handle = assert_speaker_contract(MockSpeaker(audible=False), sound, duration_s=1.0)
    # The mock emits nothing, so it must not claim its end time was observed.
    assert handle.measured is False


def test_mock_sensors_contract(mock_sensors):
    assert_sensor_contract(mock_sensors)


def test_mock_speaker_declares_it_emits_nothing():
    # The experiment loop uses this to skip the playback wait in simulation.
    assert MockSpeaker(audible=False).emits_sound is False


# --- real drivers (opt in with -m hardware) --------------------------------
@_hardware
def test_real_hydrophone_contract(real_hydrophone):
    cfg = _hw_cfg()
    path, meta = assert_hydrophone_contract(
        real_hydrophone, 2.0, cfg.hardware.hydrophone.sample_rate, honours_request=True
    )
    assert not meta.silent, f"captured silence (peak {meta.peak_dbfs:.1f} dBFS) — check the preamp"
    assert meta.clipped_fraction == 0.0, "capture is clipping; reduce preamp gain"
    assert meta.dropped_frames == 0, "input overflow during capture"
    path.unlink(missing_ok=True)


@_hardware
def test_real_speaker_contract():
    cfg = _hw_cfg()
    speaker = build_speaker(cfg)
    sound = sorted(DEFAULT_CAPTURE_POOL_DIR.glob("*.wav"))[0]
    try:
        handle = assert_speaker_contract(speaker, sound, duration_s=1.0)
        # A field speaker must report a measured end time; the experiment loop
        # cannot otherwise know when it is safe to record the response.
        assert handle.measured is True
        amp = getattr(speaker, "amp", None)
        if amp is not None:
            assert amp.is_enabled() is False, "amplifier left enabled after stop()"
    finally:
        closer = getattr(speaker, "close", None)
        if closer is not None:
            closer()


@_hardware
def test_real_sensors_contract(real_sensors):
    reading = assert_sensor_contract(real_sensors)
    assert reading.temperature_c is not None, "DS18B20 returned no reading"
    # No pressure/GPS/battery hardware on this build: those must stay None
    # rather than being filled with a plausible-looking value.
    assert reading.depth_m is None
    assert reading.gps_lat is None and reading.gps_lon is None
    assert reading.battery_v is None
