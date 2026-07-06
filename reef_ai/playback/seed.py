"""Seed the sound library from real reef WAVs so the loop has something to play.

For simulation we register a handful of recordings as "soundscapes" across the
canonical categories, computing lightweight metadata (duration, sample rate,
dominant frequencies). These are stand-in stimuli; a real deployment would
curate validated healthy-reef playlists.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from reef_ai.playback.library import SoundLibrary

# Category -> filename-prefix preference (H/D/R labels in the tutorial set).
# "Healthy Reef" prefers H-labelled recordings; others fall back to any.
_CATEGORY_PREFIX = {
    "Healthy Reef": "H.",
    "Morning Reef": "H.",
    "Night Reef": "H.",
    "Shrimp-rich": "H.",
    "Fish-rich": "H.",
}


def _dominant_freqs(path: Path, k: int = 3, max_seconds: float = 5.0) -> tuple[list[float], int, float]:
    data, sr = sf.read(str(path))
    if data.ndim > 1:
        data = data.mean(axis=1)
    duration = len(data) / sr
    clip = data[: int(max_seconds * sr)] if len(data) > max_seconds * sr else data
    if len(clip) < 16:
        return [], int(sr), float(duration)
    spec = np.abs(np.fft.rfft(clip * np.hanning(len(clip))))
    freqs = np.fft.rfftfreq(len(clip), d=1.0 / sr)
    top = np.argsort(spec)[::-1][:k]
    return [round(float(freqs[i]), 1) for i in sorted(top)], int(sr), float(duration)


def seed_sound_library(
    library: SoundLibrary,
    pool_dir: Path,
    per_category: int = 1,
    max_total: int = 6,
) -> int:
    """Register up to ``max_total`` soundscapes. Idempotent (name-keyed)."""
    pool = sorted(Path(pool_dir).glob("*.wav"))
    if not pool:
        return library.count()

    added = 0
    for category, prefix in _CATEGORY_PREFIX.items():
        matches = [p for p in pool if p.name.startswith(prefix)] or pool
        for p in matches[:per_category]:
            if library.count() >= max_total:
                break
            freqs, sr, duration = _dominant_freqs(p)
            library.add(
                name=f"{category}:{p.stem}",
                path=p,
                category=category,
                duration_s=round(duration, 2),
                sample_rate=sr,
                dominant_freqs=freqs,
                target_species=None,
                location="tutorial_sample_data",
                quality="reference",
            )
            added += 1
        if library.count() >= max_total:
            break
    return library.count()
