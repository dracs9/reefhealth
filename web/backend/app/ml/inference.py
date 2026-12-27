"""Thin wrapper between the web app and the repo's ML core.

Two models, both from ``reef_ai.health_model.assessor``:

* ``fast`` — ``HeuristicBackend``: TF-free, derived from real acoustic indices,
  explicitly **not validated**.
* ``full`` — ``ReefHealthPipeline`` (SurfPerch embeddings + ReefSet probe +
  health estimator). Its sound-event profile is validated (0.85 balanced acc on
  ReefSet). Its health score is experimental: the estimator was developed on
  Indonesian reefs and is unvalidated elsewhere.

The file-level result is whatever the core returns for the recording, never a
re-aggregation of segments, so web, station and research numbers agree.
Classes are Degraded / Restored / Healthy. There is no "noisy" class; boat noise
is reported as an indicator.
"""

from __future__ import annotations

import importlib.util
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal

from reef_ai.health_model.assessor import CLASS_NAMES, HeuristicBackend
from reefhealth.paths import CHECKPOINTS_DIR, SURFPERCH_SAVEDMODEL
from reefhealth.preprocessing.audio import load_segments

from app.ml import indicators as ind
from app.ml import spectrogram

ModelName = Literal["fast", "full"]
Progress = Callable[[str], None]

VALIDATION_NOTE = (
    "Experimental estimate — not a validated health measurement. The health model was "
    "developed on Indonesian (Sulawesi) reef recordings; scores for other regions, "
    "hydrophones or depths are unvalidated. Sound-event detections (Full model) are "
    "validated at 0.85 balanced accuracy on ReefSet."
)


@dataclass
class SegmentOut:
    index: int
    start_s: float
    predicted_class: str
    probabilities: dict[str, float]
    health_score: float
    indicators: dict[str, Any]


@dataclass
class AnalysisResult:
    model: ModelName
    model_version: str
    validated: bool
    predicted_class: str
    probabilities: dict[str, float]
    health_score: float
    indicators: dict[str, Any]
    band_energy: dict[str, Any]
    segments: list[SegmentOut]
    spectrogram_png: bytes
    spectrogram_meta: dict[str, Any]
    duration_s: float
    sample_rate: int
    soundscape: dict[str, Any] | None = None
    # Full model only: are the health model's inputs inside its training range?
    domain_check: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Model availability + one-time loading
# ---------------------------------------------------------------------------
def full_model_status(estimator_name: str) -> tuple[bool, str | None]:
    """Whether the Full model can run here, and why not if it can't."""
    from reefhealth.models.reefset_probe import DEFAULT_PROBE_PATH

    if importlib.util.find_spec("tensorflow") is None:
        return False, "TensorFlow is not installed in this worker."
    if not (SURFPERCH_SAVEDMODEL / "saved_model.pb").exists():
        return False, "The SurfPerch model files are not available on this server."
    if not (CHECKPOINTS_DIR / f"index_health_{estimator_name}.pkl").exists():
        return False, "The health-estimator checkpoint is missing."
    if not Path(DEFAULT_PROBE_PATH).exists():
        return False, "The ReefSet sound-event probe checkpoint is missing."
    return True, None


class ModelRegistry:
    """Holds loaded models for the lifetime of a worker process."""

    def __init__(self, estimator_name: str = "logistic_regression") -> None:
        self.estimator_name = estimator_name
        self.heuristic = HeuristicBackend()
        self._pipeline = None
        self._lock = threading.Lock()

    def pipeline(self):
        with self._lock:
            if self._pipeline is None:
                ok, why = full_model_status(self.estimator_name)
                if not ok:
                    raise RuntimeError(f"The Full model is unavailable: {why}")
                from reefhealth.inference.pipeline import ReefHealthPipeline

                self._pipeline = ReefHealthPipeline.from_checkpoint(
                    estimator_name=self.estimator_name
                )
            return self._pipeline

    def warm_up(self) -> None:
        """Load whatever can be loaded now, so the first job isn't slow."""
        if full_model_status(self.estimator_name)[0]:
            self.pipeline().backbone._ensure_loaded()  # noqa: SLF001 — loads the TF SavedModel


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def _proba(d: dict[str, float]) -> dict[str, float]:
    return {c: float(d[c]) for c in CLASS_NAMES}


DOMAIN_Z_LIMIT = 4.0


def domain_check(estimator, features: dict[str, float]) -> dict[str, Any] | None:
    """Compare recording-level features with the estimator's training distribution.

    Uses the fitted StandardScaler inside the estimator's own pipeline. A feature
    more than ``DOMAIN_Z_LIMIT`` training SDs from the training mean is out of
    domain; a logistic model then saturates and its probabilities stop meaning
    confidence. Returns None if the estimator exposes no scaler.
    """
    pipe = getattr(estimator, "_pipeline", None)
    scaler = dict(getattr(pipe, "steps", [])).get("scaler")
    names = getattr(estimator, "feature_names", None)
    if scaler is None or names is None or not hasattr(scaler, "mean_"):
        return None
    z = {n: (float(features[n]) - float(mu)) / float(sd)
         for n, mu, sd in zip(names, scaler.mean_, scaler.scale_) if n in features and sd > 0}
    out = sorted(((n, v) for n, v in z.items() if abs(v) > DOMAIN_Z_LIMIT), key=lambda kv: -abs(kv[1]))
    return {
        "in_domain": not out,
        "z_limit": DOMAIN_Z_LIMIT,
        "max_abs_z": max((abs(v) for v in z.values()), default=0.0),
        "out_of_range": [{"feature": n, "z": round(v, 1),
                          "value": round(float(features[n]), 2),
                          "train_mean": round(float(scaler.mean_[list(names).index(n)]), 2)}
                         for n, v in out[:5]],
    }


def analyze(path: str | Path, model: ModelName, registry: ModelRegistry,
            progress: Progress = lambda stage: None) -> AnalysisResult:
    path = Path(path)

    progress("segmenting")
    audio = load_segments(path)
    if not audio.segments:
        raise ValueError(
            f"No complete 5-second segment in this recording "
            f"({audio.total_duration_s:.1f} s)."
        )

    progress("extracting")
    seg_ind, seg_bands, lamont_rows = [], [], []
    for seg in audio.segments:
        i, b, lam = ind.segment_indicators(seg.waveform_native, seg.native_sr)
        seg_ind.append(i)
        seg_bands.append(b)
        lamont_rows.append(lam)
    png, spec_meta = spectrogram.render(path)
    file_ind: dict[str, Any] = dict(ind.aggregate(seg_ind))
    file_bands = ind.aggregate(seg_bands)

    progress("classifying")
    soundscape = None
    domain = None
    if model == "fast":
        h = registry.heuristic
        rec = h.estimate_from_indices(lamont_rows)
        seg_est = [h.estimate_from_indices([r]) for r in lamont_rows]
        seg_rows = [(e.predicted_class, _proba(e.class_probabilities), e.health_score)
                    for e in seg_est]
        model_version, validated = rec.model_version, False
        rec_class, rec_proba, rec_score = (
            rec.predicted_class, _proba(rec.class_probabilities), rec.health_score
        )
        file_ind["boat_noise_fraction"] = rec.boat_noise_fraction
        file_ind["boat_noise_source"] = "lf_dominance_proxy"
        for i, e in zip(seg_ind, seg_est):
            i["boat_noise_fraction"] = e.boat_noise_fraction
    else:
        pipe = registry.pipeline()
        res = pipe.run(path)
        domain = domain_check(pipe.health_estimator, res.features)
        seg_rows = [(s.predicted_class, _proba(s.class_probabilities), s.health_score)
                    for s in res.segment_results]
        model_version = f"reefhealth-pipeline:{registry.estimator_name}"
        validated = False   # health score is experimental; detections are validated
        rec_class, rec_proba, rec_score = (
            res.predicted_class, _proba(res.class_probabilities), res.health_score
        )
        file_ind["boat_noise_fraction"] = res.anthropogenic_fraction()
        file_ind["boat_noise_source"] = "reefset_probe"
        soundscape = {
            "top_sounds": [{"label": str(k), "p": round(float(v), 4)} for k, v in res.top_sounds(8)],
            "biophony_fraction": res.biophony_fraction(),
            "anthropogenic_fraction": res.anthropogenic_fraction(),
            "profile": {str(k): float(v) for k, v in res.soundscape_profile.items()},
            "detector": "SurfPerch embeddings + ReefSet probe (0.85 balanced accuracy)",
        }

    segments = [
        SegmentOut(index=k, start_s=float(seg.offset_s), predicted_class=cls,
                   probabilities=proba, health_score=float(score),
                   indicators={**seg_ind[k], "bands": seg_bands[k]})
        for k, (seg, (cls, proba, score)) in enumerate(zip(audio.segments, seg_rows))
    ]

    return AnalysisResult(
        model=model,
        model_version=model_version,
        validated=validated,
        predicted_class=rec_class,
        probabilities=rec_proba,
        health_score=float(rec_score),
        indicators=file_ind,
        band_energy=file_bands,
        segments=segments,
        spectrogram_png=png,
        spectrogram_meta=spec_meta,
        duration_s=float(audio.total_duration_s),
        sample_rate=int(audio.native_sr),
        soundscape=soundscape,
        domain_check=domain,
    )
