"""Driver selection: config -> concrete hardware drivers.

The rule this module exists to enforce: **a real deployment never silently
falls back to a mock.** The previous behaviour (``station._build_speaker``)
caught any exception and returned a silent ``MockSpeaker``, so a dead audio
backend produced a station that appeared to run, emitted nothing, and recorded
the result as reef data.

Here, fallback is allowed only when ``hardware.profile == "mock"`` — i.e. the
operator has declared this a simulation. Under any other profile a missing or
misconfigured device raises :class:`HardwareError` at startup.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from reef_ai.hardware.errors import HardwareError
from reef_ai.hardware.interfaces import Hydrophone, SensorArray, Speaker
from reef_ai.hardware.mock import MockHydrophone, MockSensorArray, MockSpeaker

if TYPE_CHECKING:  # pragma: no cover
    from reef_ai.config import PlatformConfig

logger = logging.getLogger("reef_ai.hardware.registry")

MOCK_PROFILE = "mock"

HYDROPHONE_BACKENDS = ("mock", "usb")
SPEAKER_BACKENDS = ("mock", "laptop", "i2s")
SENSOR_BACKENDS = ("mock", "pi")


def is_simulation(cfg: "PlatformConfig") -> bool:
    """True when the operator has declared this a simulation run."""
    return cfg.hardware.profile == MOCK_PROFILE


def resolve_speaker_backend(cfg: "PlatformConfig") -> str:
    """Effective speaker backend, honouring the deprecated top-level field.

    ``speaker_backend`` / ``speaker_blocking`` predate the hardware block and
    are still used by ``scripts/run_station_cycle.py --speaker`` and existing
    YAML. They win only while the hardware block is untouched.
    """
    if cfg.hardware.speaker.backend != "mock":
        return cfg.hardware.speaker.backend
    return cfg.speaker_backend


def build_hydrophone(cfg: "PlatformConfig") -> Hydrophone:
    backend = cfg.hardware.hydrophone.backend
    if backend == "mock":
        _refuse_mock(cfg, "hydrophone")
        return MockHydrophone(cfg.capture_pool_dir, seed=cfg.seed)
    if backend == "usb":
        from reef_ai.hardware.usb_hydrophone import UsbHydrophone

        return _build(
            cfg,
            "hydrophone",
            lambda: UsbHydrophone(cfg.hardware.hydrophone, prefix=cfg.deployment_id),
            lambda: MockHydrophone(cfg.capture_pool_dir, seed=cfg.seed),
        )
    raise HardwareError(
        f"Unknown hydrophone backend {backend!r}; expected one of {HYDROPHONE_BACKENDS}"
    )


def build_speaker(cfg: "PlatformConfig") -> Speaker:
    backend = resolve_speaker_backend(cfg)
    if backend == "mock":
        return MockSpeaker(audible=False)
    if backend == "laptop":
        from reef_ai.hardware.local_speaker import LaptopSpeaker

        blocking = cfg.hardware.speaker.blocking if (
            cfg.hardware.speaker.backend != "mock"
        ) else cfg.speaker_blocking
        return _build(
            cfg,
            "speaker",
            lambda: LaptopSpeaker(blocking=blocking, device=cfg.hardware.speaker.device),
            lambda: MockSpeaker(audible=False),
        )
    if backend == "i2s":
        from reef_ai.hardware.pi_speaker import I2SSpeaker

        return _build(
            cfg,
            "speaker",
            lambda: I2SSpeaker(cfg.hardware.speaker, max_spl_db=cfg.playback.max_spl_db),
            lambda: MockSpeaker(audible=False),
        )
    raise HardwareError(
        f"Unknown speaker backend {backend!r}; expected one of {SPEAKER_BACKENDS}"
    )


def build_sensors(cfg: "PlatformConfig") -> SensorArray:
    backend = cfg.hardware.sensors.backend
    if backend == "mock":
        _refuse_mock(cfg, "sensors")
        return MockSensorArray(seed=cfg.seed)
    if backend == "pi":
        from reef_ai.hardware.pi_sensors import PiSensorArray

        return _build(
            cfg,
            "sensors",
            lambda: PiSensorArray(cfg.hardware.sensors),
            lambda: MockSensorArray(seed=cfg.seed),
        )
    raise HardwareError(
        f"Unknown sensor backend {backend!r}; expected one of {SENSOR_BACKENDS}"
    )


# --- internals -------------------------------------------------------------
def _build(cfg: "PlatformConfig", device: str, real, fallback):
    """Construct a real driver; fall back to a mock ONLY in simulation."""
    try:
        return real()
    except Exception as exc:
        if not is_simulation(cfg):
            raise HardwareError(
                f"{device} driver unavailable under hardware profile "
                f"{cfg.hardware.profile!r}: {exc}"
            ) from exc
        logger.warning(
            "%s driver unavailable (%s); using a mock because hardware.profile is %r",
            device,
            exc,
            cfg.hardware.profile,
        )
        return fallback()


def _refuse_mock(cfg: "PlatformConfig", device: str) -> None:
    """Refuse to attach a mock device to a station labelled as real hardware."""
    if not is_simulation(cfg):
        raise HardwareError(
            f"hardware.profile={cfg.hardware.profile!r} but the {device} backend is "
            "'mock'. A real deployment must not record simulated data as field data — "
            f"set hardware.{device}.backend, or set hardware.profile to 'mock'."
        )
