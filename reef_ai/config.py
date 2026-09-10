"""Platform configuration for reef_ai.

Follows the same dataclass-defaults + YAML-overlay pattern as
``reefhealth.config`` so deployment settings are reproducible and snapshot-able.
Defaults live in code; a YAML file supplies overrides only.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict, is_dataclass
from pathlib import Path
from typing import Any, Optional, Union

import yaml

from reefhealth.paths import ARTIFACTS_ROOT, REPO_ROOT

# Default location of the seedable sound library (soundscape WAVs to play).
DEFAULT_SOUND_LIBRARY_DIR: Path = ARTIFACTS_ROOT / "sound_library"

# Default pool the MockHydrophone "captures" from (real labeled reef audio).
DEFAULT_CAPTURE_POOL_DIR: Path = (
    REPO_ROOT / "datasets" / "tutorial_sample_data" / "sample_data"
)

# Where real hydrophone drivers write their captures.
DEFAULT_CAPTURE_DIR: Path = ARTIFACTS_ROOT / "captures"


def _default_db_url() -> str:
    # SQLAlchemy accepts posix-style paths on Windows.
    return f"sqlite:///{(ARTIFACTS_ROOT / 'reef_ai.db').as_posix()}"


@dataclass
class DecisionThresholds:
    """Rule-based decision-engine parameters.

    Restoration playback targets *degraded* reefs (low health score). We avoid
    playing when boat noise dominates (masking + disturbance), and we run a
    fraction of silent *control* cycles so observed changes can be compared
    against no-playback baselines (scientific necessity, not an optimisation).
    """

    health_score_max_for_playback: float = 60.0   # play only if reef looks degraded/restoring
    boat_noise_max: float = 0.35                   # skip if anthropogenic fraction above this
    control_fraction: float = 0.25                 # share of eligible cycles run silent
    cooldown_s: float = 1800.0                     # min seconds between playbacks
    allowed_hours: tuple[int, ...] = ()            # e.g. dawn/dusk windows; empty = any hour


@dataclass
class PlaybackCaps:
    """Hard safety limits on playback. Louder/longer is NOT assumed better.

    ``max_volume`` is a *digital* gain cap. It only becomes an acoustic cap once
    the projector is calibrated: set ``max_spl_db`` together with the speaker's
    ``calibration_spl_db_at_1m`` and the controller converts the SPL limit into
    a digital gain. Uncalibrated, the session is recorded ``calibrated=0`` so a
    gain cap is never mistaken for a sound-pressure cap.
    """

    max_volume: float = 0.8            # normalised 0..1; never exceed
    default_volume: float = 0.5
    max_duration_s: float = 900.0
    default_duration_s: float = 300.0
    max_spl_db: Optional[float] = None  # dB re 1 uPa @ 1 m; None = uncalibrated


@dataclass
class CaptureConfig:
    baseline_seconds: float = 60.0
    post_seconds: float = 60.0
    sample_rate: int = 32000


@dataclass
class HydrophoneConfig:
    """Capture device selection + calibration constants.

    The calibration fields default to ``None`` on purpose: without a measured
    sensitivity we can only report dBFS, and reporting a fabricated dB re 1 uPa
    would be worse than reporting nothing. See docs/CALIBRATION.md.
    """

    backend: str = "mock"                          # "mock" | "usb"
    device: Optional[Union[int, str]] = None       # sounddevice index or name substring
    channels: int = 1
    sample_rate: int = 32000                       # native capture rate
    gain_db: float = 0.0                           # digital trim applied at capture
    capture_dir: Optional[Path] = None             # None -> DEFAULT_CAPTURE_DIR
    subtype: str = "PCM_24"
    clip_threshold: float = 0.999                  # |sample| at/above this counts as clipped
    silence_dbfs: float = -70.0                    # peak below this flags a silent capture

    # Calibration (dB re 1 uPa). All three required; any None -> uncalibrated.
    sensitivity_db_re_1v_per_upa: Optional[float] = None
    system_gain_db: float = 0.0                    # analog preamp gain ahead of the ADC
    full_scale_v: Optional[float] = None           # ADC full-scale in volts (peak)


@dataclass
class SpeakerConfig:
    """Output device selection, amplifier control and projector calibration."""

    backend: str = "mock"                          # "mock" | "laptop" | "i2s"
    device: Optional[Union[int, str]] = None       # explicit device; never the default on hardware
    blocking: bool = True                          # field default: WAIT for playback to finish
    amp_enable_pin: Optional[int] = None           # BCM pin driving the MAX98357A SD line
    amp_enable_active_high: bool = True
    amp_warmup_s: float = 0.2                      # settle time after enabling the amp

    # Calibration: measured SPL at 1 m for a reference file at calibration_gain.
    calibration_spl_db_at_1m: Optional[float] = None
    calibration_gain: float = 1.0


@dataclass
class SensorConfig:
    """Environmental sensors.

    The current BOM (docs/Hardware.md) has only a DS18B20 temperature probe.
    Depth/GPS/battery have no hardware, so the driver returns ``None`` for them
    rather than a plausible-looking fake.
    """

    backend: str = "mock"                          # "mock" | "pi"
    ds18b20_id: Optional[str] = None               # None -> autodetect first 28-* on 1-Wire
    w1_root: str = "/sys/bus/w1/devices"
    depth_source: Optional[str] = None             # no pressure sensor in the BOM
    gps_source: Optional[str] = None               # no GPS in the BOM
    battery_adc: Optional[str] = None              # no battery monitor in the BOM


@dataclass
class HardwareConfig:
    """Per-device driver selection. ``profile`` is persisted to the DB.

    ``profile`` is a free-form label (e.g. "mock", "pi-v1") written to
    ``deployments.hardware_profile`` so field data is never mislabelled as
    simulation. Any profile other than "mock" disables silent driver fallback:
    a missing device raises instead of quietly becoming a mock.
    """

    profile: str = "mock"
    settle_s: float = 2.0                          # gap between playback end and post capture
    hydrophone: HydrophoneConfig = field(default_factory=HydrophoneConfig)
    speaker: SpeakerConfig = field(default_factory=SpeakerConfig)
    sensors: SensorConfig = field(default_factory=SensorConfig)


@dataclass
class PlatformConfig:
    deployment_id: str = "sim-deployment-01"
    site_name: str = "simulation"
    db_url: str = field(default_factory=_default_db_url)
    sound_library_dir: Path = field(default_factory=lambda: DEFAULT_SOUND_LIBRARY_DIR)
    capture_pool_dir: Path = field(default_factory=lambda: DEFAULT_CAPTURE_POOL_DIR)

    # Assessor backend: "heuristic" (fast, TF-free, deterministic) or
    # "pipeline" (the validated ReefHealthPipeline; loads TensorFlow + SurfPerch).
    assessor_backend: str = "heuristic"
    health_estimator_name: str = "logistic_regression"

    # DEPRECATED: use hardware.speaker.backend / hardware.speaker.blocking.
    # Kept so existing YAML and CLI flags keep working; the driver registry
    # mirrors them forward when the hardware block is left at its default.
    speaker_backend: str = "mock"
    speaker_blocking: bool = False

    seed: int = 1337
    thresholds: DecisionThresholds = field(default_factory=DecisionThresholds)
    playback: PlaybackCaps = field(default_factory=PlaybackCaps)
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    hardware: HardwareConfig = field(default_factory=HardwareConfig)

    # -- construction / serialisation --------------------------------------
    @classmethod
    def load(cls, path: Optional[Union[str, Path]] = None) -> "PlatformConfig":
        """Build a config, overlaying a YAML file if given."""
        cfg = cls()
        if path is None:
            return cfg
        with open(path, "r", encoding="utf-8") as fh:
            overrides = yaml.safe_load(fh) or {}
        return cfg.merge(overrides)

    def merge(self, overrides: dict[str, Any]) -> "PlatformConfig":
        """Recursively overlay a dict of overrides, rejecting unknown keys."""
        data = _as_plain(self)
        _deep_update(data, overrides)
        return _from_plain(type(self), data)

    def to_dict(self) -> dict[str, Any]:
        return _as_plain(self)

    def to_yaml(self, path: Union[str, Path]) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            yaml.safe_dump(self.to_dict(), fh, sort_keys=False)


# --- helpers (small, local; mirror reefhealth.config semantics) -----------

# Nested dataclass fields, keyed by BOTH the class and its name. Under
# ``from __future__ import annotations`` a field's ``.type`` is the *string*
# "DecisionThresholds", not the class, so the name lookup is what actually
# fires. Keying on the class too keeps this correct if annotations stop being
# stringified. Without this, nested YAML overrides silently produce raw dicts.
_NESTED_TYPES: dict[Any, type] = {}
for _nested in (
    DecisionThresholds,
    PlaybackCaps,
    CaptureConfig,
    HydrophoneConfig,
    SpeakerConfig,
    SensorConfig,
    HardwareConfig,
):
    _NESTED_TYPES[_nested] = _nested
    _NESTED_TYPES[_nested.__name__] = _nested

# Fields rehydrated to Path (or None) rather than left as str.
_PATH_FIELDS = frozenset({"sound_library_dir", "capture_pool_dir", "capture_dir"})


def _as_plain(obj: Any) -> Any:
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: _as_plain(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, tuple):
        return list(obj)
    return obj


def _deep_update(base: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if k not in base:
            raise KeyError(f"Unknown config key: {k!r}")
        if isinstance(v, dict) and isinstance(base[k], dict):
            _deep_update(base[k], v)
        else:
            base[k] = v


def _from_plain(cls: type, data: dict) -> Any:
    kwargs: dict[str, Any] = {}
    field_types = {f.name: f.type for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    for name, value in data.items():
        nested = _NESTED_TYPES.get(field_types.get(name))
        if name in _PATH_FIELDS:
            kwargs[name] = Path(value) if value is not None else None
        elif isinstance(value, dict) and nested is not None:
            kwargs[name] = _from_plain(nested, value)
        elif name == "allowed_hours" and isinstance(value, list):
            kwargs[name] = tuple(value)
        else:
            kwargs[name] = value
    return cls(**kwargs)
