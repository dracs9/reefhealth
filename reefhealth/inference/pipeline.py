"""End-to-end reef health inference pipeline.

    WAV file
      → AudioProcessor     : load · resample · segment
      → EcoacousticIndices : ACI_LF/HF, SPL_LF/HF  (on native-SR waveform)
      → SurfPerchBackbone  : embedding (1280-d) + reef logits (38)
      → SurfPerchFeatures  : fish-call presence + phonic richness
      → aggregate to recording level
      → ReefHealthEstimator: calibrated probabilities + 0-100 health score

The pipeline returns a ``RecordingResult`` with per-segment and recording-level
data so downstream code can inspect time-resolved patterns.

Usage
-----
    from reefhealth.inference.pipeline import ReefHealthPipeline
    pipe = ReefHealthPipeline.from_checkpoint()
    result = pipe.run("path/to/file.wav")
    print(result.health_score, result.predicted_class)
"""

from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from reefhealth.datasets.lamont2021 import FISH_SOUND_TYPES
from reefhealth.features.ecoacoustic_indices import compute_lamont_indices
from reefhealth.health.index_health import (
    CLASS_NAMES,
    ReefHealthEstimator,
    health_score_from_proba,
)
from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.models.reefset_probe import ReefSetProbe, DEFAULT_PROBE_PATH
from reefhealth.paths import CHECKPOINTS_DIR
from reefhealth.preprocessing.audio import load_segments

# Suppress TF noise by default in inference mode
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
warnings.filterwarnings("ignore")


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class SegmentResult:
    """Features and predictions for a single 5-s segment."""

    offset_s: float
    # Acoustic indices (computed at native SR)
    aci_lf: float
    aci_hf: float
    spl_lf: float
    spl_hf: float
    # Fish-call presence (from SurfPerch)
    fish_presence: dict[str, int]   # FISH_SOUND_TYPES keys → 0/1
    phonic_richness: float          # number of call types present in this segment
    # SurfPerch embedding (stored for optional downstream use)
    embedding: np.ndarray           # (1280,)
    # Per-segment health prediction
    health_score: float
    predicted_class: str
    class_probabilities: dict[str, float]   # {Degraded:, Restored:, Healthy:}


@dataclass
class RecordingResult:
    """Recording-level health assessment aggregated from all segments."""

    path: Path
    site: str                     # from folder name — NOT a health label
    n_segments: int
    # Recording-level features (aggregated per rules in surfperch_features.py)
    features: dict[str, float]    # 15 Lamont-compatible features
    # Health prediction
    health_score: float           # 0-100, ordinal expected value
    predicted_class: str          # Degraded / Restored / Healthy
    class_probabilities: dict[str, float]
    # Per-segment breakdown
    segment_results: list[SegmentResult]
    # Embedding centroid (mean over segments) for optional downstream use
    embedding_mean: np.ndarray    # (1280,)
    # Validated soundscape profile: mean ReefSet-probe probability per sound
    # class over segments (empty if no probe). This is the ecologically
    # meaningful, validated output — unlike the health score on out-of-domain
    # audio, these detections were validated at 0.85 acc on ReefSet.
    soundscape_profile: dict[str, float] = field(default_factory=dict)

    def top_sounds(self, k: int = 6) -> list[tuple[str, float]]:
        """Top-k detected sound classes by mean probability."""
        return sorted(self.soundscape_profile.items(),
                      key=lambda kv: -kv[1])[:k]

    def anthropogenic_fraction(self) -> float:
        """Mean probability mass on anthropogenic (boat/bomb/mechanical) classes."""
        return float(sum(v for k, v in self.soundscape_profile.items()
                         if k.startswith("anthrop")))

    def biophony_fraction(self) -> float:
        """Mean probability mass on biophony (bioph_*) classes."""
        return float(sum(v for k, v in self.soundscape_profile.items()
                         if k.startswith("bioph")))

    def time_series_df(self) -> pd.DataFrame:
        """Return a DataFrame of per-segment health scores over time."""
        rows = []
        for s in self.segment_results:
            row = {"offset_s": s.offset_s, "health_score": s.health_score,
                   "predicted_class": s.predicted_class}
            row.update({f"P({c})": s.class_probabilities[c] for c in CLASS_NAMES})
            row.update(s.fish_presence)
            row["phonic_richness"] = s.phonic_richness
            rows.append(row)
        return pd.DataFrame(rows)

    def summary(self) -> str:
        lines = [
            f"File         : {self.path.name}",
            f"Site (folder): {self.site}  ← location label, NOT health",
            f"Segments     : {self.n_segments}",
            f"Health Score : {self.health_score:.1f} / 100",
            f"Predicted    : {self.predicted_class}",
            "Probabilities: " + "  ".join(
                f"P({c})={v:.3f}" for c, v in self.class_probabilities.items()
            ),
            f"Phonic rich. : {self.features['Phonic richness']:.2f}",
            f"ACI_HF       : {self.features['ACI_HF']:.1f}",
            f"ACI_LF       : {self.features['ACI_LF']:.1f}",
        ]
        detected = [k for k in FISH_SOUND_TYPES if self.features.get(k, 0)]
        lines.append(f"Calls present: {detected or 'none'}")
        if self.soundscape_profile:
            top = "  ".join(f"{n}={p:.2f}" for n, p in self.top_sounds(5))
            lines.append(f"Top sounds   : {top}")
            lines.append(f"Biophony/Anthrop: {self.biophony_fraction():.2f} / "
                         f"{self.anthropogenic_fraction():.2f}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
class ReefHealthPipeline:
    """End-to-end pipeline: WAV → Reef Health Score.

    Parameters
    ----------
    health_estimator:
        Fitted ``ReefHealthEstimator``. Load via ``from_checkpoint()``.
    backbone:
        ``SurfPerchBackbone`` instance (lazy-loads TF on first call).
    batch_size:
        Number of 5-s segments per SurfPerch forward pass.
    """

    def __init__(
        self,
        health_estimator: ReefHealthEstimator,
        backbone: Optional[SurfPerchBackbone] = None,
        reefset_probe: Optional[ReefSetProbe] = None,
        fish_threshold: float = 0.15,
        batch_size: int = 16,
    ) -> None:
        self.health_estimator = health_estimator
        self.backbone = backbone or SurfPerchBackbone(batch_size=batch_size)
        self.reefset_probe = reefset_probe
        self.fish_threshold = fish_threshold
        if self.reefset_probe is None:
            warnings.warn(
                "No ReefSetProbe loaded — fish-call features will be all-zero. "
                "Train one with scripts/train_reefset_probe.py.",
                stacklevel=2,
            )

    @classmethod
    def from_checkpoint(
        cls,
        estimator_name: str = "logistic_regression",
        ckpt_dir: Path = CHECKPOINTS_DIR,
        probe_path: Path = DEFAULT_PROBE_PATH,
        fish_threshold: float = 0.15,
        batch_size: int = 16,
    ) -> "ReefHealthPipeline":
        """Load the saved health estimator + ReefSet probe and build a pipeline."""
        ckpt_path = ckpt_dir / f"index_health_{estimator_name}.pkl"
        if not ckpt_path.exists():
            raise FileNotFoundError(
                f"Checkpoint not found: {ckpt_path}\n"
                "Run scripts/train_health_model.py --save-best first."
            )
        estimator = ReefHealthEstimator.load(ckpt_path)

        probe = None
        if Path(probe_path).exists():
            probe = ReefSetProbe.load(probe_path)
        return cls(
            health_estimator=estimator,
            reefset_probe=probe,
            fish_threshold=fish_threshold,
            batch_size=batch_size,
        )

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #
    def run(self, wav_path: str | Path, site: str = "unknown") -> RecordingResult:
        """Process a single WAV file and return a ``RecordingResult``.

        Parameters
        ----------
        wav_path:
            Path to the audio file.
        site:
            Optional site label (e.g. parsed from folder name). Does NOT affect
            the health score — used only for result annotation.
        """
        wav_path = Path(wav_path)
        audio = load_segments(wav_path)

        if not audio.segments:
            raise ValueError(
                f"No complete 5-s segments found in {wav_path} "
                f"(duration={audio.total_duration_s:.1f}s)."
            )

        # ---- Step 1: ecoacoustic indices (native SR) -------------------
        index_rows: list[dict[str, float]] = []
        for seg in audio.segments:
            idx = compute_lamont_indices(seg.waveform_native, seg.native_sr)
            index_rows.append(idx)

        # ---- Step 2: SurfPerch embeddings (32 kHz) ---------------------
        batch_32k = np.stack([s.waveform_32k for s in audio.segments])
        embeddings, _reef_logits = self.backbone.embed_segments_batched(
            list(batch_32k)
        )

        # ---- Step 3: fish-call features from the ReefSet embedding probe
        fish_cols = list(FISH_SOUND_TYPES)
        soundscape_profile: dict[str, float] = {}
        if self.reefset_probe is not None:
            fish_presence_batch = self.reefset_probe.fish_call_presence_batch(
                embeddings, threshold=self.fish_threshold
            )  # (N, 10)
            # Validated soundscape profile: mean probe probability per class
            class_proba = self.reefset_probe.predict_proba(embeddings)   # (N, C)
            mean_p = class_proba.mean(axis=0)
            soundscape_profile = {
                c: float(mean_p[k]) for k, c in enumerate(self.reefset_probe.classes)
            }
        else:
            # No probe: emit zeros (logit head is known-broken — never use it)
            fish_presence_batch = np.zeros((len(embeddings), len(fish_cols)),
                                           dtype=np.int32)

        # ---- Step 4: assemble feature vector per segment ---------------
        seg_feature_rows: list[dict[str, float]] = []
        for i, (idx_dict, fish_row) in enumerate(zip(index_rows, fish_presence_batch)):
            row = dict(idx_dict)
            phonic_r = float(fish_row.sum())
            row["Phonic richness"] = phonic_r
            for j, col in enumerate(fish_cols):
                row[col] = float(fish_row[j])
            seg_feature_rows.append(row)

        feature_names = list(seg_feature_rows[0].keys())
        X_segs = np.array(
            [[r[f] for f in feature_names] for r in seg_feature_rows],
            dtype=np.float32,
        )

        # Per-segment predictions
        proba_segs = self.health_estimator.predict_proba(X_segs)   # (N, 3)
        scores_segs = health_score_from_proba(proba_segs)           # (N,)
        pred_segs = self.health_estimator.predict(X_segs)           # (N,)

        seg_results: list[SegmentResult] = []
        for i, seg in enumerate(audio.segments):
            seg_results.append(SegmentResult(
                offset_s=seg.offset_s,
                aci_lf=index_rows[i]["ACI_LF"],
                aci_hf=index_rows[i]["ACI_HF"],
                spl_lf=index_rows[i]["SPL_LF"],
                spl_hf=index_rows[i]["SPL_HF"],
                fish_presence={col: int(fish_presence_batch[i, j])
                               for j, col in enumerate(fish_cols)},
                phonic_richness=float(fish_presence_batch[i].sum()),
                embedding=embeddings[i],
                health_score=float(scores_segs[i]),
                predicted_class=CLASS_NAMES[pred_segs[i]],
                class_probabilities={c: float(proba_segs[i, k])
                                     for k, c in enumerate(CLASS_NAMES)},
            ))

        # ---- Step 5: recording-level aggregation -----------------------
        recording_features = self._aggregate_features(
            index_rows, fish_presence_batch, fish_cols
        )
        rec_feat_vec = np.array(
            [[recording_features[f] for f in feature_names]], dtype=np.float32
        )
        rec_proba = self.health_estimator.predict_proba(rec_feat_vec)[0]   # (3,)
        rec_score = float(health_score_from_proba(rec_proba[np.newaxis])[0])
        rec_pred = CLASS_NAMES[int(np.argmax(rec_proba))]

        return RecordingResult(
            path=wav_path,
            site=site,
            n_segments=len(audio.segments),
            features=recording_features,
            health_score=rec_score,
            predicted_class=rec_pred,
            class_probabilities={c: float(rec_proba[k]) for k, c in enumerate(CLASS_NAMES)},
            segment_results=seg_results,
            embedding_mean=embeddings.mean(axis=0),
            soundscape_profile=soundscape_profile,
        )

    @staticmethod
    def _aggregate_features(
        index_rows: list[dict[str, float]],
        fish_presence_batch: np.ndarray,   # (N, 10)
        fish_cols: list[str],
    ) -> dict[str, float]:
        """Aggregate segment features to recording level.

        Rules:
        * ACI / SPL: mean over segments (stable integrator of soundscape energy)
        * Fish-call binary columns: max over segments (was it ever present?)
        * Phonic richness: mean count of call types per segment (matches Lamont
          annotation convention — expert assessed per recording)
        """
        features: dict[str, float] = {}

        # Continuous indices: mean
        for key in ("ACI_LF", "ACI_HF", "SPL_LF", "SPL_HF"):
            features[key] = float(np.mean([r[key] for r in index_rows]))

        # Phonic richness: mean of per-segment counts
        features["Phonic richness"] = float(fish_presence_batch.sum(axis=1).mean())

        # Binary fish-call presence: OR across segments (max)
        col_max = fish_presence_batch.max(axis=0)
        for j, col in enumerate(fish_cols):
            features[col] = float(col_max[j])

        return features

    def run_manifest(
        self,
        manifest: pd.DataFrame,
        max_files: Optional[int] = None,
        verbose: bool = True,
    ) -> pd.DataFrame:
        """Run the pipeline on every row of a recording manifest DataFrame.

        Parameters
        ----------
        manifest:
            DataFrame with at least ``path`` and ``site`` columns (as returned
            by ``reefhealth.datasets.coral_sound_explorer.index_recordings``).
        max_files:
            Optional limit for quick testing.
        verbose:
            Print progress per file.

        Returns
        -------
        DataFrame with one row per recording: path, site, health_score,
        predicted_class, class probabilities, and all 15 Lamont features.
        """
        rows_df = manifest if max_files is None else manifest.head(max_files)
        results: list[dict] = []
        n = len(rows_df)

        for i, (_, row) in enumerate(rows_df.iterrows()):
            try:
                res = self.run(wav_path=row["path"], site=row.get("site", "unknown"))  # pyright: ignore[reportArgumentType]
            except Exception as exc:
                if verbose:
                    print(f"  SKIP [{i+1}/{n}] {Path(row['path']).name}: {exc}")  # pyright: ignore[reportArgumentType]
                continue

            if verbose:
                print(f"  [{i+1}/{n}] {Path(row['path']).name} | "  # pyright: ignore[reportArgumentType]
                      f"score={res.health_score:.1f} | {res.predicted_class}")

            top = res.top_sounds(1)
            rec_row = {
                "path": str(row["path"]),
                "site": res.site,
                "n_segments": res.n_segments,
                "health_score": res.health_score,
                "predicted_class": res.predicted_class,
                **{f"P({c})": res.class_probabilities[c] for c in CLASS_NAMES},
                # Validated soundscape descriptors (from the ReefSet probe)
                "dominant_sound": top[0][0] if top else "",
                "dominant_sound_p": round(top[0][1], 3) if top else 0.0,
                "biophony_frac": round(res.biophony_fraction(), 3),
                "anthrop_frac": round(res.anthropogenic_fraction(), 3),
                **res.features,
            }
            results.append(rec_row)

        return pd.DataFrame(results)
