"""ReefSet embedding probe — the CORRECT SurfPerch sound-event detector.

Why this exists
---------------
SurfPerch's ``reef_label`` head is a weak auxiliary output: top-1 accuracy on
ReefSet clips is ~random (0.014). But its 1280-d EMBEDDINGS are highly
discriminative — a linear probe reaches ~0.81 balanced accuracy across 37 reef
sound classes (95% top-5). This module trains and serves that probe.

The probe replaces the hand-built ``LAMONT_COLUMN_TO_SURFPERCH`` logit mapping
in ``surfperch_features.py`` (which never fired). Workflow:

    waveform → SurfPerch embedding (1280) → probe → P(37 reef classes)
             → aggregate to 10 Lamont fish-call groups → presence + phonic richness

These are sound-EVENT detections, validated on ReefSet ground truth. They feed
the health model as ecological features; they are NOT health labels themselves.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from reefhealth.datasets.lamont2021 import FISH_SOUND_TYPES
from reefhealth.paths import CHECKPOINTS_DIR

DEFAULT_PROBE_PATH = CHECKPOINTS_DIR / "reefset_embedding_probe.pkl"

# Map each Lamont fish-call column → the ReefSet sound classes that compose it.
# Class names (not indices) so the probe's own class ordering is authoritative.
LAMONT_COLUMN_TO_REEFSET: dict[str, list[str]] = {
    "Growl":     ["bioph_growl", "bioph_low_growl"],
    "Knock":     ["bioph_knock", "bioph_knock_croak_a",
                  "bioph_knock_croak_b", "bioph_knock_croak_c"],
    "Grunt":     ["bioph_grouper_a", "bioph_grouper_groan"],
    "Scrape":    ["bioph_stridulation"],
    "Whoop":     ["bioph_whup"],
    "Raspberry": ["bioph_rattle", "bioph_rattle_response"],
    "Purr":      ["bioph_pulse", "bioph_chatter"],
    "Laugh":     ["bioph_series_a", "bioph_series_b"],
    "Croak":     ["bioph_croak"],
    "Foghorn":   ["bioph_midshipman", "bioph_holocentrus"],
}
assert set(LAMONT_COLUMN_TO_REEFSET) == set(FISH_SOUND_TYPES)


@dataclass
class ReefSetProbe:
    """A calibrated classifier on SurfPerch embeddings → reef sound classes.

    Attributes
    ----------
    pipeline:
        Fitted sklearn pipeline (StandardScaler + calibrated classifier).
    classes:
        Class names in the order the pipeline's predict_proba columns follow.
    metadata:
        Free-form dict (training config, CV scores, n_per_class, etc.).
    """

    # Any, not Pipeline: this module unpickles an sklearn estimator rather than
    # constructing one, so it deliberately does not import sklearn.
    pipeline: Any = None
    classes: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ #
    # Inference on embeddings
    # ------------------------------------------------------------------ #
    def predict_proba(self, embeddings: np.ndarray) -> np.ndarray:
        """(N, 1280) embeddings → (N, n_classes) class probabilities."""
        if self.pipeline is None:
            raise RuntimeError("Probe not fitted/loaded.")
        if embeddings.ndim == 1:
            embeddings = embeddings[np.newaxis]
        return self.pipeline.predict_proba(embeddings)

    def predict(self, embeddings: np.ndarray) -> np.ndarray:
        """Return predicted class names (N,)."""
        proba = self.predict_proba(embeddings)
        return np.array(self.classes)[np.argmax(proba, axis=1)]

    # ------------------------------------------------------------------ #
    # Aggregate to Lamont fish-call groups
    # ------------------------------------------------------------------ #
    def _class_index(self, name: str) -> Optional[int]:
        try:
            return self.classes.index(name)
        except ValueError:
            return None

    def group_proba(self, embeddings: np.ndarray) -> np.ndarray:
        """(N, 1280) → (N, 10) probability per Lamont fish-call group.

        Group probability = sum of member-class probabilities (probability that
        ANY call type in the group is the dominant sound). Columns follow
        FISH_SOUND_TYPES order.
        """
        proba = self.predict_proba(embeddings)             # (N, n_classes)
        cols = list(FISH_SOUND_TYPES)
        out = np.zeros((len(proba), len(cols)), dtype=np.float32)
        for j, col in enumerate(cols):
            idxs = [i for i in (self._class_index(c)
                                for c in LAMONT_COLUMN_TO_REEFSET[col]) if i is not None]
            if idxs:
                out[:, j] = proba[:, idxs].sum(axis=1)
        return out

    def fish_call_presence_batch(
        self, embeddings: np.ndarray, threshold: float = 0.5,
    ) -> np.ndarray:
        """(N, 1280) → (N, 10) binary presence per Lamont group."""
        return (self.group_proba(embeddings) >= threshold).astype(np.int32)

    def recording_fish_features(
        self, embeddings: np.ndarray, threshold: float = 0.5,
    ) -> dict[str, float]:
        """Aggregate segment embeddings → recording-level Lamont fish features.

        * Binary columns: OR over segments (was the call ever present?).
        * Phonic richness: mean number of call groups present per segment.
        """
        presence = self.fish_call_presence_batch(embeddings, threshold)  # (N,10)
        cols = list(FISH_SOUND_TYPES)
        col_max = presence.max(axis=0)
        result: dict[str, float] = {col: int(col_max[j]) for j, col in enumerate(cols)}
        result["Phonic richness"] = float(presence.sum(axis=1).mean())
        return result

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def save(self, path: Path = DEFAULT_PROBE_PATH) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            pickle.dump(self, fh)
        return path

    @classmethod
    def load(cls, path: Path = DEFAULT_PROBE_PATH) -> "ReefSetProbe":
        with open(path, "rb") as fh:
            obj = pickle.load(fh)
        if not isinstance(obj, cls):
            raise TypeError(f"Expected ReefSetProbe, got {type(obj)}")
        return obj
