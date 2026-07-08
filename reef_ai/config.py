"""Platform configuration for reef_ai.

Follows the same dataclass-defaults + YAML-overlay pattern as
``reefhealth.config`` so deployment settings are reproducible and snapshot-able.
Defaults live in code; a YAML file supplies overrides only.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict, is_dataclass
from pathlib import Path
from typing import Any, Optional

import yaml

from reefhealth.paths import ARTIFACTS_ROOT, REPO_ROOT

# Default location of the seedable sound library (soundscape WAVs to play).
DEFAULT_SOUND_LIBRARY_DIR: Path = ARTIFACTS_ROOT / "sound_library"

# Default pool the MockHydrophone "captures" from (real labeled reef audio).
DEFAULT_CAPTURE_POOL_DIR: Path = (
    REPO_ROOT / "datasets" / "tutorial_sample_data" / "sample_data"
)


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
    """Hard safety limits on playback. Louder/longer is NOT assumed better."""

    max_volume: float = 0.8            # normalised 0..1; never exceed
    default_volume: float = 0.5
    max_duration_s: float = 900.0
    default_duration_s: float = 300.0


@dataclass
class CaptureConfig:
    baseline_seconds: float = 60.0
    post_seconds: float = 60.0
    sample_rate: int = 32000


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

    # Speaker backend: "mock" (log only, silent) or "laptop" (audible playback
    # through the host's default output device via sounddevice).
    speaker_backend: str = "mock"
    speaker_blocking: bool = False   # if laptop: wait for playback to finish

    seed: int = 1337
    thresholds: DecisionThresholds = field(default_factory=DecisionThresholds)
    playback: PlaybackCaps = field(default_factory=PlaybackCaps)
    capture: CaptureConfig = field(default_factory=CaptureConfig)

    # -- construction / serialisation --------------------------------------
    @classmethod
    def load(cls, path: Optional[str | Path] = None) -> "PlatformConfig":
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

    def to_yaml(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            yaml.safe_dump(self.to_dict(), fh, sort_keys=False)


# --- helpers (small, local; mirror reefhealth.config semantics) -----------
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
        ftype = field_types.get(name)
        if name in ("sound_library_dir", "capture_pool_dir"):
            kwargs[name] = Path(value)
        elif isinstance(value, dict) and ftype in (DecisionThresholds, PlaybackCaps, CaptureConfig):
            kwargs[name] = _from_plain(ftype, value)
        elif name == "allowed_hours" and isinstance(value, list):
            kwargs[name] = tuple(value)
        else:
            kwargs[name] = value
    return cls(**kwargs)
