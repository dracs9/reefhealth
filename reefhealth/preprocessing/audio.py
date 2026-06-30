"""Audio I/O and segmentation (ROADMAP step 6).

Planned API (kept here so callers can import against stable signatures):

    load_audio(path, cfg)         -> np.ndarray         (mono, cfg.sample_rate)
    segment(waveform, cfg)        -> list[np.ndarray]   (fixed cfg.segment_seconds)
    normalize(waveform, mode)     -> np.ndarray
"""

from __future__ import annotations

import numpy as np

from reefhealth.config import AudioConfig


def load_audio(path, cfg: AudioConfig) -> np.ndarray:  # noqa: ANN001
    raise NotImplementedError("Audio loading — ROADMAP step 6.")


def segment(waveform: np.ndarray, cfg: AudioConfig) -> list[np.ndarray]:
    raise NotImplementedError("Segmentation — ROADMAP step 6.")
