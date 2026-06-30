"""Standard ecoacoustic indices used in reef-health literature (ROADMAP step 4).

These are the validated, interpretable features that bridge audio to health and
that the Lamont 2021 ground truth is expressed in. Each function will operate on
a mono waveform at a known sample rate and return a scalar.

Planned indices (with canonical references):
  * ACI  — Acoustic Complexity Index            (Pieretti et al. 2011)
  * ADI  — Acoustic Diversity Index             (Villanueva-Rivera et al. 2011)
  * AEI  — Acoustic Evenness Index              (Villanueva-Rivera et al. 2011)
  * BI   — Bioacoustic Index                    (Boelman et al. 2007)
  * NDSI — Normalised Difference Soundscape Idx (Kasten et al. 2012)
  * H    — Acoustic Entropy (temporal x spectral) (Sueur et al. 2008)
  * SPL_LF / SPL_HF — band-limited sound pressure level (cf. Lamont 2021)

These can be computed with scikit-maad / librosa; signatures are fixed now so the
health layer and feature store can be wired against them.
"""

from __future__ import annotations

import numpy as np


def acoustic_complexity_index(waveform: np.ndarray, sample_rate: int) -> float:
    raise NotImplementedError("ACI — ROADMAP step 4.")


def bioacoustic_index(waveform: np.ndarray, sample_rate: int) -> float:
    raise NotImplementedError("BI — ROADMAP step 4.")


def ndsi(waveform: np.ndarray, sample_rate: int) -> float:
    raise NotImplementedError("NDSI — ROADMAP step 4.")


def acoustic_entropy(waveform: np.ndarray, sample_rate: int) -> float:
    raise NotImplementedError("Acoustic entropy H — ROADMAP step 4.")


def band_spl(waveform: np.ndarray, sample_rate: int, fmin: float, fmax: float) -> float:
    raise NotImplementedError("Band-limited SPL — ROADMAP step 4.")
