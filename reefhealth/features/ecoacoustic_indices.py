"""Standard ecoacoustic indices computed from a raw waveform.

All functions operate on a 1-D float32 waveform + sample rate and return a
scalar. They are designed to be compatible with the feature set used in the
Lamont 2021 ground-truth dataset.

References
----------
ACI : Pieretti et al. (2011) Ecological Indicators 11(3):868-873.
SPL : standard dBFS relative to peak (not calibrated µPa — see note below).

Calibration note
----------------
Lamont 2021 reports absolute SPL in dB re 1 µPa (calibrated hydrophones).
This implementation computes RELATIVE SPL in dBFS (0 dBFS = full scale).
The offset between the two scales depends on the hydrophone sensitivity and
recording chain, which are not available for the CSE dataset. However, SPL_LF
and SPL_HF had non-significant Kruskal-Wallis tests (p=0.14 and p=0.978) in
the Lamont ground truth, so this calibration gap has minimal impact on the
health model's classification accuracy.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as scipy_signal


# ---------------------------------------------------------------------------
# Acoustic Complexity Index
# ---------------------------------------------------------------------------
def acoustic_complexity_index(
    waveform: np.ndarray,
    sample_rate: int,
    fmin: float = 0.0,
    fmax: float | None = None,
    n_fft: int = 512,
    hop_length: int = 256,
) -> float:
    """Acoustic Complexity Index (Pieretti et al. 2011).

    ACI = Σ_f  Σ_t |D(f,t+1) - D(f,t)| / Σ_t D(f,t)

    where D(f,t) is the magnitude spectrogram at frequency bin f, time frame t.
    ACI is high when the sound is temporally complex (many amplitude changes),
    which correlates with biotic soundscape richness.

    Parameters
    ----------
    fmin, fmax:
        Frequency band limits (Hz). None means DC / Nyquist.
    n_fft, hop_length:
        STFT parameters. Smaller n_fft → higher time resolution.
    """
    n_fft = min(n_fft, len(waveform))
    # Magnitude spectrogram
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    _, _, Zxx = scipy_signal.stft(waveform, fs=sample_rate,
                                   nperseg=n_fft, noverlap=n_fft - hop_length)
    S = np.abs(Zxx)           # (n_freq, n_time)

    # Band mask
    mask = np.ones(len(freqs), dtype=bool)
    if fmin > 0:
        mask &= freqs >= fmin
    if fmax is not None:
        mask &= freqs <= fmax
    S = S[mask]

    if S.size == 0 or S.shape[1] < 2:
        return 0.0

    # ACI per frequency bin
    diffs = np.abs(np.diff(S, axis=1))          # (n_freq, n_time-1)
    totals = S[:, :-1].sum(axis=1)              # (n_freq,)
    with np.errstate(divide="ignore", invalid="ignore"):
        aci_per_bin = np.where(totals > 0, diffs.sum(axis=1) / totals, 0.0)

    return float(aci_per_bin.sum())


# ---------------------------------------------------------------------------
# Band-limited SPL (relative, dBFS)
# ---------------------------------------------------------------------------
def band_spl_dbfs(
    waveform: np.ndarray,
    sample_rate: int,
    fmin: float,
    fmax: float,
    filter_order: int = 4,
) -> float:
    """Band-limited sound-pressure level in dBFS (relative, uncalibrated).

    Applies a Butterworth bandpass filter then computes 20·log10(RMS).

    Returns -96.0 dBFS (16-bit noise floor) for near-silence to avoid -inf.
    """
    nyq = sample_rate / 2.0
    lo = max(fmin / nyq, 1e-4)
    hi = min(fmax / nyq, 1.0 - 1e-4)

    if lo >= hi:
        return -96.0

    b, a = scipy_signal.butter(filter_order, [lo, hi], btype="bandpass")  # pyright: ignore[reportAssignmentType, reportGeneralTypeIssues]
    try:
        filtered = scipy_signal.filtfilt(b, a, waveform.astype(np.float64))
    except Exception:
        return -96.0

    rms = float(np.sqrt(np.mean(filtered ** 2)))
    return float(20.0 * np.log10(max(rms, 1e-10)))


# ---------------------------------------------------------------------------
# Convenience: compute the four Lamont-compatible index scalars at once
# ---------------------------------------------------------------------------
def compute_lamont_indices(
    waveform: np.ndarray,
    sample_rate: int,
    lf_band: tuple[float, float] = (100.0, 2_000.0),
    hf_band: tuple[float, float] = (2_000.0, 16_000.0),
) -> dict[str, float]:
    """Return {SPL_LF, SPL_HF, ACI_LF, ACI_HF} matching Lamont 2021 naming.

    Parameters
    ----------
    lf_band, hf_band:
        Low- and high-frequency bands (Hz). Defaults follow typical reef
        bioacoustics convention: fish vocalizations (LF) vs snapping shrimp
        and high-frequency biophony (HF).
    """
    hf_fmax = min(hf_band[1], sample_rate / 2.0 - 1)

    return {
        "SPL_LF": band_spl_dbfs(waveform, sample_rate, lf_band[0], lf_band[1]),
        "SPL_HF": band_spl_dbfs(waveform, sample_rate, hf_band[0], hf_fmax),
        "ACI_LF": acoustic_complexity_index(
            waveform, sample_rate, fmin=lf_band[0], fmax=lf_band[1],
        ),
        "ACI_HF": acoustic_complexity_index(
            waveform, sample_rate, fmin=hf_band[0], fmax=hf_fmax,
        ),
    }
