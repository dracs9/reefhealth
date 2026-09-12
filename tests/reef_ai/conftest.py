"""Shared fixtures for the reef_ai suite.

The one thing every test here needs is a directory of WAVs: ``MockHydrophone``
serves them as captures, and ``seed_sound_library`` registers a few as playback
stimuli. That pool used to be hard-wired to ``datasets/tutorial_sample_data``,
which is 1.5 GB and gitignored — so the whole suite only ran on a machine that
happened to have the research dataset. On a fresh clone, on CI, or on the Pi
station (which deliberately carries ~5 WAVs, not 1.5 GB) it failed with
``FileNotFoundError`` before a single assertion ran.

``audio_pool`` resolves real reef audio when it is available and synthesizes a
small stand-in when it is not, so the suite is meaningful everywhere.

Synthetic audio is a last resort and is never disguised as reef data: the files
carry no ``H.``/``D.``/``R.`` prefix (those are health labels in this project),
and using them emits a warning. That is safe because these tests assert
*structure* — schemas, ranges, ordering, persistence — and never a scientific
value. Anything that must hold against real reef recordings belongs in
``reefhealth``'s own validation, not here.
"""

from __future__ import annotations

import os
import warnings
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from reef_ai.config import DEFAULT_CAPTURE_POOL_DIR
from reefhealth.paths import REPO_ROOT

#: Environment override, so a station whose curated pool lives elsewhere can
#: point the suite at it: ``REEF_AI_TEST_AUDIO=/path/to/wavs pytest ...``
AUDIO_POOL_ENV = "REEF_AI_TEST_AUDIO"

#: What the Raspberry Pi guide copies to the board (docs/RASPBERRY_PI_4.md §2).
SEED_POOL_DIR = REPO_ROOT / "datasets" / "seed_pool"

# --- synthesis parameters --------------------------------------------------
# 32 kHz is SurfPerch's native rate, so synthetic captures skip resampling.
# 10 s yields exactly two complete 5 s segments (SURFPERCH_SEGMENT_SAMPLES),
# which clears the assessors' "no complete segment" error while staying far
# cheaper than the 60 s research clips — this audio also runs through SurfPerch
# on a Raspberry Pi during the slow tests.
SYNTH_SAMPLE_RATE = 32_000
SYNTH_SECONDS = 10.0
SYNTH_FILES = 5
SYNTH_SEED = 1337


def _has_wavs(directory: Path) -> bool:
    return directory.is_dir() and any(directory.glob("*.wav"))


def _synthesize_pool(out_dir: Path) -> Path:
    """Write a deterministic stand-in pool of non-silent, non-degenerate WAVs.

    Broadband noise plus a couple of faint tones: silence would trip the
    silence flag and leave the spectral indices degenerate, and a pure tone
    would too. The values mean nothing biologically — they exist so the
    plumbing has something real-shaped to carry.
    """
    rng = np.random.default_rng(SYNTH_SEED)
    n = int(SYNTH_SECONDS * SYNTH_SAMPLE_RATE)
    t = np.arange(n, dtype=np.float64) / SYNTH_SAMPLE_RATE

    for i in range(SYNTH_FILES):
        signal = 0.05 * rng.standard_normal(n)
        # A low "chorus" band and a high "snapping" band, faintly.
        signal += 0.02 * np.sin(2 * np.pi * (180.0 + 40.0 * i) * t)
        signal += 0.01 * np.sin(2 * np.pi * (4200.0 + 300.0 * i) * t)
        signal = np.clip(signal, -1.0, 1.0)
        # No H./D./R. prefix: those denote measured reef health in this project
        # and must never be attached to invented audio.
        sf.write(
            str(out_dir / f"synthetic_reef_{i + 1:02d}.wav"),
            signal.astype(np.float32),
            SYNTH_SAMPLE_RATE,
            subtype="PCM_16",
        )
    return out_dir


@pytest.fixture(scope="session")
def audio_pool(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A directory of WAVs for the suite: real reef audio if present, else synthetic.

    Resolution order: ``$REEF_AI_TEST_AUDIO`` if set (authoritative — no
    fallback to other datasets), else the tutorial pool, else the Pi seed pool,
    else synthesized. The tutorial pool is preferred over the seed pool so a dev
    box behaves identically whether or not the seed pool exists.
    """
    override = os.environ.get(AUDIO_POOL_ENV)
    if override:
        # An explicit override is authoritative. If it holds no WAVs we fall
        # through to synthesis rather than quietly using a different dataset —
        # silently substituting audio the operator did not ask for is exactly
        # the class of bug this project refuses to ship.
        candidates = [Path(override)]
    else:
        candidates = [DEFAULT_CAPTURE_POOL_DIR, SEED_POOL_DIR]

    for candidate in candidates:
        if _has_wavs(candidate):
            return candidate

    pool = _synthesize_pool(tmp_path_factory.mktemp("synthetic_audio"))
    warnings.warn(
        f"No reef audio found (looked in: "
        f"{', '.join(str(c) for c in candidates)}). Using {SYNTH_FILES} "
        f"SYNTHETIC {SYNTH_SECONDS:.0f}s WAVs from {pool}. Structural assertions "
        f"still hold, but any health score produced in this run is meaningless. "
        f"Set {AUDIO_POOL_ENV} to a directory of real recordings to change this.",
        stacklevel=2,
    )
    return pool


@pytest.fixture(scope="session")
def sample_wav(audio_pool: Path) -> Path:
    """A single WAV from the pool, for tests that just need one file."""
    matches = sorted(audio_pool.glob("*.wav"))
    if not matches:
        raise FileNotFoundError(f"no *.wav in audio pool {audio_pool}")
    return matches[0]
