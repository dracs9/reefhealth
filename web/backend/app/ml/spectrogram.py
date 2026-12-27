"""Whole-recording Mel spectrogram → PNG + axis metadata.

The PNG has no axes; the frontend draws Time (s) and Frequency (kHz) from
``meta``. Long recordings are read in blocks and average-pooled in time to at
most ``MAX_COLUMNS`` columns, so memory stays flat for hour-long files.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

import librosa
import numpy as np
import soundfile as sf
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image

N_FFT = 2048
HOP = 512
N_MELS = 128
MAX_COLUMNS = 2400
IMAGE_HEIGHT = 256
TOP_DB = 80.0
BLOCK_SECONDS = 30.0

# Light sequential map from the design system: white → pale blue → cyan → navy.
CMAP = LinearSegmentedColormap.from_list(
    "marine", ["#FFFFFF", "#BFE3F5", "#22B5E3", "#0B3A5C"]
)
TICK_KHZ = [0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40, 80]


def _mel_power_pooled(path: Path) -> tuple[np.ndarray, int, float]:
    info = sf.info(str(path))
    sr = int(info.samplerate)
    total_frames = max(1, info.frames // HOP)
    pool = max(1, math.ceil(total_frames / MAX_COLUMNS))
    mel_fb = librosa.filters.mel(sr=sr, n_fft=N_FFT, n_mels=N_MELS, fmin=0.0, fmax=sr / 2)

    block = int(BLOCK_SECONDS * sr) // (HOP * pool) * (HOP * pool) or HOP * pool
    columns: list[np.ndarray] = []
    carry = np.zeros((N_MELS, 0), dtype=np.float32)
    for chunk in sf.blocks(str(path), blocksize=block, overlap=N_FFT - HOP,
                           dtype="float32", always_2d=True):
        y = chunk.mean(axis=1)
        if len(y) < N_FFT:
            y = np.pad(y, (0, N_FFT - len(y)))
        stft = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP, center=False)) ** 2
        mel = np.concatenate([carry, (mel_fb @ stft).astype(np.float32)], axis=1)
        usable = mel.shape[1] // pool * pool
        if usable:
            columns.append(mel[:, :usable].reshape(N_MELS, -1, pool).mean(axis=2))
        carry = mel[:, usable:]
    if carry.shape[1]:
        columns.append(carry.mean(axis=1, keepdims=True))
    return np.concatenate(columns, axis=1), sr, float(info.duration)


def render(path: str | Path) -> tuple[bytes, dict[str, Any]]:
    """Return (png_bytes, meta)."""
    mel, sr, duration = _mel_power_pooled(Path(path))
    db = librosa.power_to_db(mel, ref=float(mel.max()) or 1.0, top_db=TOP_DB)
    norm = (db - db.min()) / max(float(db.max() - db.min()), 1e-6)
    rgb = (CMAP(norm[::-1])[:, :, :3] * 255).astype(np.uint8)   # high freq at top
    img = Image.fromarray(rgb).resize((rgb.shape[1], IMAGE_HEIGHT), Image.Resampling.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)

    fmax = sr / 2
    mel_max = float(librosa.hz_to_mel(fmax))
    ticks = [
        {"khz": k, "y_frac": 1.0 - float(librosa.hz_to_mel(k * 1000.0)) / mel_max}
        for k in TICK_KHZ if k * 1000.0 < fmax * 0.98
    ]
    meta = {
        "duration_s": duration,
        "sample_rate": sr,
        "fmax_hz": fmax,
        "width": img.width,
        "height": img.height,
        "freq_scale": "mel",
        "freq_ticks": ticks,
        "colormap": ["#FFFFFF", "#BFE3F5", "#22B5E3", "#0B3A5C"],
        "db_range": TOP_DB,
    }
    return buf.getvalue(), meta
