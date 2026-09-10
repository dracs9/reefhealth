"""SurfPerch backbone wrapper — real implementation.

SurfPerch is a TF2 SavedModel (Google/Williams et al. 2024), reef-fine-tuned
from Perch. Used here as a FROZEN embedding extractor following the
SurfPerch-paper transfer workflow: waveform -> 1280-dim embedding vector, then
a shallow probe is trained downstream.

Model I/O (confirmed empirically against the SavedModel signature):
  input  'inputs'     : (batch, 160000) float32   — 5 s @ 32 kHz
  output 'embedding'  : (batch, 1280)   float32   — backbone features (use this)
  output 'reef_label' : (batch, 38)     float32   — log-prob of 38 reef events
  output 'frontend'   : (batch, 500, 128) float32 — mel frontend (viz only)
  (plus genus/family/order/label/fsd50k_label for the full Perch taxonomy)

Reef-label taxonomy (38 classes from reef_label.csv, excluding meta 'all_reefs'):
  anthrop_* — anthropogenic noise (boat, bomb, mechanical)
  bioph_*   — biophony (fish sounds, crackle, snapping shrimp-adjacent, …)
  geoph_*   — geophony (ambient, waves)

Constraint: this module requires tensorflow (installed in the project venv).
The import is deferred so ``import reefhealth`` never pulls TF into the PyTorch
process. The preferred deployment pattern is to run embed() once and cache the
results to artifacts/embeddings/*.npz (as the training scripts do, e.g.
scripts/train_reefset_probe.py --reuse-cache).

Reference: Williams et al. (2024) "Leveraging the potential of large language
models in bioacoustics." arXiv 2406.12206.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from reefhealth.paths import SURFPERCH_SAVEDMODEL, SURFPERCH_REEF_LABELS

if TYPE_CHECKING:
    # Only imported at type-check time; at runtime we import lazily in __init__.
    import tensorflow as tf  # noqa: F401

log = logging.getLogger("reefhealth.surfperch")

SURFPERCH_SR = 32_000
SURFPERCH_SEGMENT_SAMPLES = 160_000     # exactly 5 s × 32 kHz
SURFPERCH_EMBEDDING_DIM = 1280
SURFPERCH_REEF_CLASSES = 38            # excludes meta-class 'all_reefs'

# Reef-label column names in the same order as the model's reef_label head.
# The CSV row "all_reefs" (index 0 in the file) is the meta/parent label that
# the model does NOT include as a separate output head; the 38 outputs correspond
# to the 38 leaf-level classes starting at CSV index 1.
_REEF_LABEL_CACHE: list[str] | None = None


def reef_label_names() -> list[str]:
    """Return the 38 ordered reef-event label names (excludes 'all_reefs')."""
    global _REEF_LABEL_CACHE
    if _REEF_LABEL_CACHE is None:
        raw = [ln.strip() for ln in SURFPERCH_REEF_LABELS.read_text().splitlines() if ln.strip()]
        _REEF_LABEL_CACHE = [label for label in raw if label != "all_reefs"]
    return _REEF_LABEL_CACHE


class SurfPerchBackbone:
    """Frozen SurfPerch embedding extractor.

    Lazy-loads TensorFlow and the SavedModel on first call to avoid pulling TF
    into a process that doesn't need it.

    Parameters
    ----------
    model_dir:
        Path to the TF2 SavedModel directory (default: ``SURFPERCH_SAVEDMODEL``).
    batch_size:
        Number of 5-s segments per forward pass. Adjust to VRAM / RAM.
    """

    def __init__(
        self,
        model_dir: Path | str = SURFPERCH_SAVEDMODEL,
        batch_size: int = 16,
    ) -> None:
        self.model_dir = Path(model_dir)
        self.batch_size = batch_size

        self._model = None      # lazy
        self._infer = None      # lazy: bound serving_default signature

    # ------------------------------------------------------------------ #
    # Lazy model loading
    # ------------------------------------------------------------------ #
    def _ensure_loaded(self):
        """Load the SavedModel once and return its bound serving signature."""
        if self._infer is not None:
            return self._infer
        try:
            import tensorflow as tf  # noqa: PLC0415
        except ImportError as e:
            raise ImportError(
                "TensorFlow is not installed in the current environment.\n"
                "Install it into the project venv with:\n"
                "  uv pip install tensorflow==2.21.0 --python .venv/Scripts/python.exe"
            ) from e

        if not self.model_dir.exists():
            raise FileNotFoundError(
                f"SurfPerch SavedModel not found at {self.model_dir}.\n"
                "Expected the 'surfperch-tensorflow2-1-v1/' directory in the repo root."
            )
        log.info("Loading SurfPerch from %s …", self.model_dir)
        self._model = tf.saved_model.load(str(self.model_dir))
        sig = self._model.signatures["serving_default"]
        self._input_key = list(sig.structured_input_signature[1].keys())[0]   # 'inputs'
        self._infer = sig
        log.info("SurfPerch loaded. Embedding dim=%d, reef classes=%d",
                 SURFPERCH_EMBEDDING_DIM, SURFPERCH_REEF_CLASSES)
        return sig

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def embed(
        self,
        waveform: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Embed a single 5-s waveform segment.

        Parameters
        ----------
        waveform:
            1-D float32 array of exactly ``SURFPERCH_SEGMENT_SAMPLES`` (160 000)
            samples at 32 kHz. Peak-normalise before passing in.

        Returns
        -------
        embedding : (1280,) float32
        reef_logits : (38,) float32  — log-probabilities for the 38 reef classes
        """
        if waveform.ndim != 1 or len(waveform) != SURFPERCH_SEGMENT_SAMPLES:
            raise ValueError(
                f"Expected 1-D waveform of length {SURFPERCH_SEGMENT_SAMPLES} "
                f"(5 s @ 32 kHz), got shape {waveform.shape}."
            )
        embeddings, logits = self.embed_batch(waveform[np.newaxis])
        return embeddings[0], logits[0]

    def embed_batch(
        self,
        batch: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Embed a batch of 5-s waveform segments.

        Parameters
        ----------
        batch:
            Float32 array of shape ``(B, 160000)``.

        Returns
        -------
        embeddings  : (B, 1280) float32
        reef_logits : (B, 38)   float32
        """
        if batch.ndim != 2 or batch.shape[1] != SURFPERCH_SEGMENT_SAMPLES:
            raise ValueError(
                f"Expected shape (B, {SURFPERCH_SEGMENT_SAMPLES}), got {batch.shape}."
            )
        infer = self._ensure_loaded()
        import tensorflow as tf  # noqa: PLC0415

        result = infer(**{self._input_key: tf.constant(batch.astype(np.float32))})
        embeddings = result["embedding"].numpy()        # (B, 1280)
        reef_logits = result["reef_label"].numpy()     # (B, 38)
        return embeddings, reef_logits

    def embed_segments_batched(
        self,
        segments: list[np.ndarray],
    ) -> tuple[np.ndarray, np.ndarray]:
        """Embed a list of segments, batching internally.

        Parameters
        ----------
        segments:
            List of float32 arrays, each of shape ``(160000,)``.

        Returns
        -------
        embeddings  : (N, 1280) float32
        reef_logits : (N, 38)   float32
        """
        if not segments:
            return (
                np.empty((0, SURFPERCH_EMBEDDING_DIM), dtype=np.float32),
                np.empty((0, SURFPERCH_REEF_CLASSES), dtype=np.float32),
            )
        all_embeds, all_logits = [], []
        for start in range(0, len(segments), self.batch_size):
            batch = np.stack(segments[start : start + self.batch_size])
            emb, logits = self.embed_batch(batch)
            all_embeds.append(emb)
            all_logits.append(logits)
        return np.concatenate(all_embeds, axis=0), np.concatenate(all_logits, axis=0)
