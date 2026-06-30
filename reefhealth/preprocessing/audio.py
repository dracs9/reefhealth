"""Audio I/O: loading, resampling, segmentation, peak normalisation.

Design note — two-pass strategy
--------------------------------
ACI and SPL are computed at the file's native sample rate so no HF information
is lost before indexing. The waveform is then resampled to 32 kHz *only* for
SurfPerch inference (which requires exactly 160 000 samples at 32 kHz per
segment). This avoids aliasing the HF snapping-shrimp band before computing
the acoustic complexity index.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

# SurfPerch canonical input shape
SURFPERCH_SR = 32_000
SURFPERCH_SEGMENT_SAMPLES = 160_000   # 5 s × 32 kHz

# Frequency bands used for ACI and SPL (matching typical reef bioacoustics).
# These replicate the LF/HF convention in Lamont 2021 (fish vocalizations vs
# snapping-shrimp / high-frequency biophony).
LF_FMIN_HZ =   100
LF_FMAX_HZ =  2_000
HF_FMIN_HZ =  2_000
HF_FMAX_HZ = 16_000   # cap at 16 kHz (below Nyquist after 32 kHz resample)


@dataclass
class AudioSegment:
    """A single fixed-length audio segment with both native and resampled waveforms.

    Attributes
    ----------
    waveform_native  : float32 array at the file's native sample rate.
                       Used for ACI / SPL computation (no HF loss).
    waveform_32k     : float32 array resampled to 32 kHz, exactly
                       SURFPERCH_SEGMENT_SAMPLES long.
                       Used for SurfPerch forward pass.
    native_sr        : native sample rate (Hz).
    offset_s         : segment start time relative to the start of the file (s).
    """

    waveform_native: np.ndarray
    waveform_32k: np.ndarray
    native_sr: int
    offset_s: float

    def duration_s(self) -> float:
        return len(self.waveform_32k) / SURFPERCH_SR   # always 5.0


@dataclass
class AudioFile:
    """Parsed representation of a single WAV file."""

    path: Path
    segments: list[AudioSegment]
    native_sr: int
    total_duration_s: float
    metadata: dict = field(default_factory=dict)

    def n_segments(self) -> int:
        return len(self.segments)


def load_segments(
    path: str | Path,
    target_sr_surfperch: int = SURFPERCH_SR,
    segment_seconds: float = 5.0,
) -> AudioFile:
    """Load a WAV file and split into non-overlapping fixed-length segments.

    Each returned segment carries:
      * the native-rate waveform (for acoustic-index computation)
      * a 32-kHz resampled waveform (for SurfPerch)

    Tail samples that don't fill a complete segment are discarded.

    Parameters
    ----------
    path:
        Path to the WAV file.
    target_sr_surfperch:
        Target sample rate for the SurfPerch waveform (default 32 000).
    segment_seconds:
        Segment length in seconds (default 5.0, matching SurfPerch).
    """
    path = Path(path)
    y_native, native_sr = sf.read(str(path), dtype="float32", always_2d=False)

    # Downmix to mono if multi-channel
    if y_native.ndim > 1:
        y_native = y_native.mean(axis=1)

    native_seg_len = int(native_sr * segment_seconds)
    target_seg_len = int(target_sr_surfperch * segment_seconds)  # 160 000

    segments: list[AudioSegment] = []
    n_complete = len(y_native) // native_seg_len

    for i in range(n_complete):
        chunk_native = y_native[i * native_seg_len : (i + 1) * native_seg_len].copy()
        chunk_native = _peak_normalise(chunk_native)

        chunk_32k = librosa.resample(
            chunk_native, orig_sr=native_sr, target_sr=target_sr_surfperch
        )
        # Guarantee exact length (resampler may be off by ±1 sample)
        chunk_32k = _pad_or_trim(chunk_32k, target_seg_len)
        chunk_32k = _peak_normalise(chunk_32k)

        segments.append(AudioSegment(
            waveform_native=chunk_native,
            waveform_32k=chunk_32k.astype(np.float32),
            native_sr=native_sr,
            offset_s=float(i * segment_seconds),
        ))

    return AudioFile(
        path=path,
        segments=segments,
        native_sr=native_sr,
        total_duration_s=float(len(y_native) / native_sr),
    )


def _peak_normalise(x: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """Peak-normalise to [-1, 1], leaving silence unchanged."""
    peak = np.max(np.abs(x))
    return x / (peak + eps) if peak > eps else x


def _pad_or_trim(x: np.ndarray, target_len: int) -> np.ndarray:
    if len(x) >= target_len:
        return x[:target_len]
    return np.pad(x, (0, target_len - len(x)))
