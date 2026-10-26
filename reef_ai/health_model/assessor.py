"""Reef-health assessment adapter.

Turns a WAV into a typed :class:`HealthEstimate`. Two interchangeable backends:

* ``PipelineBackend`` — wraps the VALIDATED ``reefhealth.inference.pipeline``
  (SurfPerch embeddings + ReefSet probe + calibrated health estimator). This is
  the scientific output; it loads TensorFlow + SurfPerch on first use.

* ``HeuristicBackend`` — a fast, TF-free, deterministic stand-in for offline
  development and tests. It derives everything from *real acoustic indices*
  (via ``reefhealth.features.ecoacoustic_indices``), never from the filename
  label, so it is honest but explicitly **NOT VALIDATED**. Its ``model_version``
  says so, and downstream reports must not present it as a validated score.

The shrimp channel is a labeled **high-frequency-energy proxy** in both backends
(there is no dedicated snapping-shrimp detector in the core yet).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

# Health-class ordering shared with the validated core.
CLASS_NAMES = ("Degraded", "Restored", "Healthy")


@dataclass
class HealthEstimate:
    """One recording's assessment. Field names match the DB HealthEstimate row."""

    health_score: float                       # 0..100
    predicted_class: str                       # Degraded | Restored | Healthy
    class_probabilities: dict[str, float]
    fish_activity: dict[str, float]            # per fish-call group (or coarse proxy)
    shrimp_activity: float                      # HF-energy PROXY (not a validated detector)
    boat_noise_fraction: float                  # anthropogenic / LF-masking proxy
    biophony_fraction: float
    acoustic_richness: float                    # phonic richness (or ACI proxy)
    model_version: str
    extra: dict[str, Any] = field(default_factory=dict)

    def as_db_kwargs(self) -> dict[str, Any]:
        return {
            "health_score": self.health_score,
            "predicted_class": self.predicted_class,
            "class_probabilities": self.class_probabilities,
            "fish_activity": self.fish_activity,
            "shrimp_activity": self.shrimp_activity,
            "boat_noise_fraction": self.boat_noise_fraction,
            "biophony_fraction": self.biophony_fraction,
            "acoustic_richness": self.acoustic_richness,
            "model_version": self.model_version,
        }

    @property
    def is_validated(self) -> bool:
        return not self.model_version.startswith("heuristic")

    def total_fish_activity(self) -> float:
        """Aggregate fish acoustic activity — the primary hypothesis metric."""
        if not self.fish_activity:
            return 0.0
        return float(sum(self.fish_activity.values()))


class AssessmentBackend(Protocol):
    def assess(self, wav_path: str | Path) -> HealthEstimate: ...


class ReefAssessor:
    """Backend-pluggable assessor. Callers depend only on ``assess``."""

    def __init__(self, backend: AssessmentBackend) -> None:
        self.backend = backend

    def assess(self, wav_path: str | Path) -> HealthEstimate:
        return self.backend.assess(wav_path)

    @classmethod
    def from_config(cls, cfg) -> "ReefAssessor":
        if getattr(cfg, "assessor_backend", "heuristic") == "pipeline":
            return cls(PipelineBackend(estimator_name=cfg.health_estimator_name))
        return cls(HeuristicBackend())


# ---------------------------------------------------------------------------
# Validated backend
# ---------------------------------------------------------------------------
class PipelineBackend:
    """Wraps the validated ReefHealthPipeline. Lazy-loads TF on first assess()."""

    def __init__(self, estimator_name: str = "logistic_regression") -> None:
        self.estimator_name = estimator_name
        self._pipe = None  # built lazily to avoid importing TF at module load

    def _pipeline(self):
        if self._pipe is None:
            from reefhealth.inference.pipeline import ReefHealthPipeline

            self._pipe = ReefHealthPipeline.from_checkpoint(
                estimator_name=self.estimator_name
            )
        return self._pipe

    def assess(self, wav_path: str | Path) -> HealthEstimate:
        from reefhealth.datasets.lamont2021 import FISH_SOUND_TYPES

        res = self._pipeline().run(wav_path)
        fish_activity = {g: float(res.features.get(g, 0.0)) for g in FISH_SOUND_TYPES}
        return HealthEstimate(
            health_score=float(res.health_score),
            predicted_class=res.predicted_class,
            class_probabilities={k: float(v) for k, v in res.class_probabilities.items()},
            fish_activity=fish_activity,
            # HF-energy proxy for shrimp (ACI_HF); explicitly not a shrimp detector.
            shrimp_activity=float(res.features.get("ACI_HF", 0.0)),
            boat_noise_fraction=float(res.anthropogenic_fraction()),
            biophony_fraction=float(res.biophony_fraction()),
            acoustic_richness=float(res.features.get("Phonic richness", 0.0)),
            model_version=f"reefhealth-pipeline:{self.estimator_name}",
            extra={"n_segments": res.n_segments,
                   "top_sounds": res.top_sounds(5)},
        )


# ---------------------------------------------------------------------------
# Heuristic backend (dev / test stand-in — NOT validated)
# ---------------------------------------------------------------------------
class HeuristicBackend:
    """TF-free, deterministic assessment from real acoustic indices.

    Derives a soundscape descriptor from SPL/ACI band energies. NOT a validated
    health model — use only for plumbing/simulation. It never reads the filename
    label, so before/after variation is honest.
    """

    MODEL_VERSION = "heuristic-indices-v0 (NOT validated)"

    def assess(self, wav_path: str | Path) -> HealthEstimate:
        from reefhealth.features.ecoacoustic_indices import compute_lamont_indices
        from reefhealth.preprocessing.audio import load_segments

        audio = load_segments(wav_path)
        if not audio.segments:
            raise ValueError(f"No complete 5-s segments in {wav_path}")

        index_rows = [
            compute_lamont_indices(seg.waveform_native, seg.native_sr)
            for seg in audio.segments
        ]
        return self.estimate_from_indices(index_rows)

    def estimate_from_indices(self, index_rows: list[dict[str, float]]) -> HealthEstimate:
        """Assess from precomputed per-segment Lamont indices.

        ``assess`` is this plus loading; callers that already hold the indices
        (e.g. to score each 5-s segment on its own) use it to avoid recomputing.
        """
        if not index_rows:
            raise ValueError("estimate_from_indices needs at least one segment")

        m_aci_lf = float(np.mean([r["ACI_LF"] for r in index_rows]))
        m_aci_hf = float(np.mean([r["ACI_HF"] for r in index_rows]))
        m_spl_lf = float(np.mean([r["SPL_LF"] for r in index_rows]))
        m_spl_hf = float(np.mean([r["SPL_HF"] for r in index_rows]))

        # Convert SPL (dB) to linear power and take band fractions (self-normalising).
        p_lf = 10.0 ** (m_spl_lf / 10.0)
        p_hf = 10.0 ** (m_spl_hf / 10.0)
        total = p_lf + p_hf + 1e-12
        biophony = float(p_hf / total)          # HF biophony (shrimp/snaps) share
        boat = float(p_lf / total)              # LF dominance -> boat/masking proxy

        # Heuristic score: HF-biophony-dominant, acoustically complex soundscapes
        # score higher. Bounded 0..100. NOT calibrated against health ground truth.
        score = float(np.clip(100.0 * biophony, 0.0, 100.0))
        probs = self._score_to_proba(score)
        pred = CLASS_NAMES[int(np.argmax([probs[c] for c in CLASS_NAMES]))]

        return HealthEstimate(
            health_score=score,
            predicted_class=pred,
            class_probabilities=probs,
            # Coarse LF-band biophony proxy (fish vocalise in LF, but so does boat
            # noise — this is a descriptor, not a per-species detection).
            fish_activity={"lf_band_index": round(m_aci_lf, 4)},
            shrimp_activity=round(m_aci_hf, 4),      # HF-energy proxy
            boat_noise_fraction=round(boat, 4),
            biophony_fraction=round(biophony, 4),
            acoustic_richness=round(m_aci_hf, 4),
            model_version=self.MODEL_VERSION,
            extra={"n_segments": len(index_rows),
                   "spl_lf": round(m_spl_lf, 2), "spl_hf": round(m_spl_hf, 2)},
        )

    @staticmethod
    def _score_to_proba(score: float) -> dict[str, float]:
        """Soft assignment over the 3 classes by proximity to anchor scores."""
        anchors = {"Degraded": 20.0, "Restored": 50.0, "Healthy": 85.0}
        # Gaussian-ish weights around anchors.
        w = {c: np.exp(-((score - a) ** 2) / (2 * 20.0 ** 2)) for c, a in anchors.items()}
        z = sum(w.values()) + 1e-12
        return {c: float(w[c] / z) for c in CLASS_NAMES}
