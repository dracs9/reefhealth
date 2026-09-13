"""Config overlay behaviour.

YAML overlay is how a field station is configured, and the hardware block is
two levels deep. A nested override that silently produces a plain dict instead
of a dataclass would surface hours later as an AttributeError on the boat, so
the rehydration is pinned here.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from reef_ai.config import (
    DecisionThresholds,
    HardwareConfig,
    HydrophoneConfig,
    PlatformConfig,
    SpeakerConfig,
)


def test_nested_override_rehydrates_dataclasses():
    cfg = PlatformConfig().merge(
        {
            "hardware": {
                "profile": "pi-v1",
                "hydrophone": {"backend": "usb", "gain_db": 6.0},
                "speaker": {"backend": "i2s", "amp_enable_pin": 17},
            },
            "thresholds": {"cooldown_s": 60.0},
        }
    )

    assert isinstance(cfg.hardware, HardwareConfig)
    assert isinstance(cfg.hardware.hydrophone, HydrophoneConfig)
    assert isinstance(cfg.hardware.speaker, SpeakerConfig)
    assert isinstance(cfg.thresholds, DecisionThresholds)

    assert cfg.hardware.profile == "pi-v1"
    assert cfg.hardware.hydrophone.gain_db == 6.0
    assert cfg.hardware.speaker.amp_enable_pin == 17
    assert cfg.thresholds.cooldown_s == 60.0

    # Untouched siblings keep their defaults rather than being dropped.
    assert cfg.hardware.sensors.backend == "mock"
    assert cfg.hardware.hydrophone.sample_rate == 32000
    assert cfg.thresholds.boat_noise_max == 0.35


def test_unknown_key_is_rejected():
    with pytest.raises(KeyError):
        PlatformConfig().merge({"hardware": {"hydrophone": {"gian_db": 6.0}}})


def test_calibration_constants_default_to_none():
    # An uncalibrated station must not start life claiming a sensitivity.
    cfg = PlatformConfig()
    assert cfg.hardware.hydrophone.sensitivity_db_re_1v_per_upa is None
    assert cfg.hardware.hydrophone.full_scale_v is None
    assert cfg.hardware.speaker.calibration_spl_db_at_1m is None
    assert cfg.playback.max_spl_db is None


def test_roundtrip_through_yaml(tmp_path: Path):
    cfg = PlatformConfig().merge({"hardware": {"profile": "pi-v1", "settle_s": 3.5}})
    path = tmp_path / "station.yaml"
    cfg.to_yaml(path)

    reloaded = PlatformConfig.load(path)
    assert reloaded.hardware.profile == "pi-v1"
    assert reloaded.hardware.settle_s == 3.5
    assert isinstance(reloaded.hardware.hydrophone, HydrophoneConfig)


def test_shipped_pi_config_loads():
    """The committed Pi profile must stay loadable — unknown keys raise."""
    path = Path("configs/station_pi4.yaml")
    if not path.exists():
        import pytest as _pytest

        _pytest.skip("configs/station_pi4.yaml not present")

    cfg = PlatformConfig.load(path)
    assert cfg.hardware.profile != "mock"
    assert cfg.hardware.hydrophone.backend == "usb"
    assert cfg.hardware.speaker.backend == "i2s"
    assert cfg.hardware.sensors.backend == "pi"
    # blocking is mandatory whenever an amp enable line is configured.
    assert cfg.hardware.speaker.blocking is True

    # Every key in the shipped file must be a real config key.
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    PlatformConfig().merge(raw)
