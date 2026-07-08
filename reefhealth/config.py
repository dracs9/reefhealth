"""Typed, hierarchical configuration.

Design goals:
  * One source of truth, fully type-hinted dataclasses (IDE + static checks).
  * YAML files express only the overrides; defaults live in code.
  * Deterministic + reproducible: every run can dump its resolved config.

Usage::

    from reefhealth.config import Config
    cfg = Config.load("configs/default.yaml")     # file overrides defaults
    cfg = Config.load()                            # pure defaults
    cfg.to_yaml("artifacts/logs/run_config.yaml")  # snapshot for reproducibility
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Mapping

import yaml


# --------------------------------------------------------------------------- #
# Sub-configs
# --------------------------------------------------------------------------- #
@dataclass
class AudioConfig:
    """Audio preprocessing parameters.

    Default sample_rate is 32 kHz to match the SurfPerch backbone front-end;
    the legacy pipeline used 44.1 kHz, which forced a resample before the model.
    """

    sample_rate: int = 32_000
    segment_seconds: float = 5.0
    mono: bool = True
    # high-pass to suppress flow/handling noise below typical reef biophony
    highpass_hz: float | None = None
    # peak/rms normalisation strategy: one of {"none", "peak", "rms"}
    normalize: str = "peak"


@dataclass
class MelConfig:
    """Mel-spectrogram parameters (used by classic features / SpecAugment)."""

    n_mels: int = 128
    n_fft: int = 2048
    hop_length: int = 512
    fmin: float = 0.0
    fmax: float | None = None


@dataclass
class BackboneConfig:
    """Embedding backbone selection.

    name:
        "surfperch"  -> local TF SavedModel (reef-specific; needs [tf] extra)
        "panns"      -> PyTorch CNN14 fallback (general AudioSet)
        "none"       -> classic ecoacoustic indices only (no deep embeddings)
    """

    name: str = "surfperch"
    freeze: bool = True            # frozen feature extractor (SurfPerch workflow)
    embedding_dim: int = 1280      # SurfPerch embedding size (confirmed empirically)
    cache_embeddings: bool = True  # write embeddings to artifacts/embeddings


@dataclass
class HealthConfig:
    """Health-estimation layer (the index -> health bridge)."""

    # ordinal classes used by Lamont 2021 ground truth
    classes: tuple[str, ...] = ("Degraded", "Restored", "Healthy")
    # produce a continuous 0-100 score in addition to the class
    regression_score: bool = True
    # validate with site-grouped CV because n is tiny (92 labelled recordings)
    cv_group_key: str = "Site"


@dataclass
class TrainConfig:
    """Training loop hyper-parameters (used once deep heads are introduced)."""

    epochs: int = 50
    batch_size: int = 32
    lr: float = 1e-3
    weight_decay: float = 1e-4
    mixed_precision: bool = True
    early_stopping_patience: int = 8
    scheduler: str = "cosine"      # {"none", "cosine", "plateau"}
    class_balanced_loss: bool = True
    spec_augment: bool = True
    num_workers: int = 4


@dataclass
class Config:
    """Top-level experiment configuration."""

    seed: int = 1337
    device: str = "auto"           # {"auto", "cpu", "cuda"}
    experiment_name: str = "default"

    audio: AudioConfig = field(default_factory=AudioConfig)
    mel: MelConfig = field(default_factory=MelConfig)
    backbone: BackboneConfig = field(default_factory=BackboneConfig)
    health: HealthConfig = field(default_factory=HealthConfig)
    train: TrainConfig = field(default_factory=TrainConfig)

    # ------------------------------------------------------------------ #
    # (de)serialisation
    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        """Build a Config from defaults, overlaying a YAML file if given."""
        cfg = cls()
        if path is not None:
            with open(path, "r", encoding="utf-8") as fh:
                overrides = yaml.safe_load(fh) or {}
            cfg = cfg.merge(overrides)
        return cfg

    def merge(self, overrides: Mapping[str, Any]) -> "Config":
        """Return a new Config with ``overrides`` applied recursively."""
        merged = _deep_merge(asdict(self), dict(overrides))
        return _from_dict(Config, merged)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_yaml(self, path: str | Path) -> None:
        """Snapshot the resolved config to ``path`` for reproducibility."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            yaml.safe_dump(self.to_dict(), fh, sort_keys=False)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into ``base`` (returns a new dict)."""
    out = dict(base)
    for key, value in override.items():
        if key not in out:
            raise KeyError(f"Unknown config key: {key!r}")
        if isinstance(out[key], dict) and isinstance(value, Mapping):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _from_dict(klass: type, data: Mapping[str, Any]) -> Any:
    """Reconstruct a (possibly nested) dataclass from a plain dict.

    Uses each field's *declared default* (not its string annotation, which is a
    string here because of ``from __future__ import annotations``) to decide
    nested-dataclass reconstruction and list->tuple coercion.
    """
    if not dataclasses.is_dataclass(klass):
        return data
    fields_by_name = {f.name: f for f in dataclasses.fields(klass)}
    kwargs: dict[str, Any] = {}
    for name, value in data.items():
        f = fields_by_name[name]
        default = _field_default(f)
        if dataclasses.is_dataclass(default) and isinstance(value, Mapping):
            kwargs[name] = _from_dict(type(default), value)
        elif isinstance(default, tuple) and isinstance(value, list):
            kwargs[name] = tuple(value)
        else:
            kwargs[name] = value
    return klass(**kwargs)


def _field_default(f: "dataclasses.Field") -> Any:
    """Return a field's default value, instantiating default_factory if present."""
    if f.default is not dataclasses.MISSING:
        return f.default
    if f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
        return f.default_factory()  # type: ignore[misc]
    return None
