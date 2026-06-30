"""SurfPerch backbone wrapper (ROADMAP step 5).

SurfPerch is a TF2 SavedModel (Google), reef-fine-tuned from Perch. Used here as
a FROZEN embedding extractor (the SurfPerch-paper transfer workflow): waveform
-> embedding vector, then a shallow probe is trained downstream.

Constraints (see memory: backbone-env-constraint):
  * Requires the [tf] extra: tensorflow + tensorflow_hub.
  * The project's main venv is PyTorch-only; prefer running this in an isolated
    TF environment and caching embeddings to artifacts/embeddings/ so all
    training stays in PyTorch.

Reference: Williams et al. (2024), "SurfPerch: Towards a general-purpose acoustic
classifier for coral reef monitoring." Model: Kaggle / TF SavedModel.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from reefhealth.paths import SURFPERCH_SAVEDMODEL


class SurfPerchBackbone:
    """Lazy wrapper around the local SurfPerch SavedModel.

    Heavy TF import is deferred to construction so importing reefhealth never
    requires TensorFlow.
    """

    def __init__(self, model_dir: Path = SURFPERCH_SAVEDMODEL) -> None:
        self.model_dir = Path(model_dir)
        raise NotImplementedError(
            "SurfPerch loading — ROADMAP step 5. Will tf.saved_model.load(model_dir) "
            "and expose the embedding output."
        )

    def embed(self, waveform: np.ndarray, sample_rate: int) -> np.ndarray:
        """Return the SurfPerch embedding for a (resampled to 32 kHz) waveform."""
        raise NotImplementedError("SurfPerch embedding — ROADMAP step 5.")
