"""Per-segment acoustic indicators for the report.

All levels are **dBFS — relative to the recorder's full scale, uncalibrated**.
They compare recordings from the same hydrophone and gain setting; they are
not sound-pressure levels in dB re 1 µPa.

Spectral indicators come from one Welch PSD per segment. ACI reuses
``reefhealth``'s implementation, and the four Lamont indices (needed by both
health backends) come from ``compute_lamont_indices`` unchanged.
"""

from __future__ import annotations

import numpy as np
from scipy import signal

from reefhealth.features.ecoacoustic_indices import (
    acoustic_complexity_index,
    compute_lamont_indices,
)

# Frequency bands for the band-energy chart (Hz).
BANDS: list[tuple[str, float, float]] = [
    ("20–100 Hz", 20.0, 100.0),
    ("100–500 Hz", 100.0, 500.0),
    ("0.5–2 kHz", 500.0, 2_000.0),
    ("2–5 kHz", 2_000.0, 5_000.0),
    ("5–10 kHz", 5_000.0, 10_000.0),
    ("10–20 kHz", 10_000.0, 20_000.0),
]
HF_BAND = (2_000.0, 20_000.0)
LF_NOISE_BAND = (20.0, 500.0)
_FLOOR_DB = -120.0

# Indicators whose file-level value is a power mean (they are in dB).
DB_KEYS = {"rms_dbfs", "lf_noise_dbfs", "spl_lf_dbfs", "spl_hf_dbfs"}


def _band_power(freqs: np.ndarray, psd: np.ndarray, lo: float, hi: float) -> float | None:
    """Mean-square power in [lo, hi) Hz, or None if the band is above Nyquist."""
    nyq = freqs[-1]
    if lo >= nyq:
        return None
    mask = (freqs >= lo) & (freqs < min(hi, nyq))
    if not mask.any():
        return None
    df = freqs[1] - freqs[0]
    return float(psd[mask].sum() * df)


def _db(power: float | None) -> float | None:
    if power is None:
        return None
    return float(max(10.0 * np.log10(max(power, 1e-30)), _FLOOR_DB))


def segment_indicators(x: np.ndarray, sr: int) -> tuple[dict[str, float | None],
                                                        dict[str, float | None],
                                                        dict[str, float]]:
    """Return (indicators, band_dbfs, lamont_indices) for one segment."""
    x = np.asarray(x, dtype=np.float64)
    freqs, psd = signal.welch(x, fs=sr, nperseg=min(4096, len(x)))
    total = float(psd.sum()) or 1e-30

    p = psd / total
    nz = p[p > 0]
    entropy = float(-(nz * np.log2(nz)).sum() / np.log2(len(p)))       # 0..1
    centroid = float((freqs * psd).sum() / total)

    hf = _band_power(freqs, psd, *HF_BAND)
    all_power = _band_power(freqs, psd, 0.0, freqs[-1] + 1)
    hf_ratio = None if hf is None or not all_power else float(hf / all_power)

    rms = float(np.sqrt(np.mean(x ** 2)))
    lamont = compute_lamont_indices(x.astype(np.float32), sr)

    indicators: dict[str, float | None] = {
        "aci": acoustic_complexity_index(x, sr),
        "spectral_entropy": entropy,
        "spectral_centroid_hz": centroid,
        "rms_dbfs": float(max(20.0 * np.log10(max(rms, 1e-10)), _FLOOR_DB)),
        "hf_energy_ratio": hf_ratio,
        "lf_noise_dbfs": _db(_band_power(freqs, psd, *LF_NOISE_BAND)),
        "aci_lf": lamont["ACI_LF"],
        "aci_hf": lamont["ACI_HF"],
        "spl_lf_dbfs": lamont["SPL_LF"],
        "spl_hf_dbfs": lamont["SPL_HF"],
    }
    bands = {name: _db(_band_power(freqs, psd, lo, hi)) for name, lo, hi in BANDS}
    return indicators, bands, lamont


def aggregate(rows: list[dict[str, float | None]]) -> dict[str, float | None]:
    """File-level value per key: power mean for dB keys, arithmetic mean otherwise.

    A key that is None in every segment (e.g. a band above Nyquist) stays None.
    """
    out: dict[str, float | None] = {}
    for key in rows[0]:
        vals = np.array([r[key] for r in rows if r[key] is not None], dtype=np.float64)
        if vals.size == 0:
            out[key] = None
        elif key in DB_KEYS or key in {b[0] for b in BANDS}:
            out[key] = float(10.0 * np.log10(np.mean(10.0 ** (vals / 10.0))))
        else:
            out[key] = float(vals.mean())
    return out
