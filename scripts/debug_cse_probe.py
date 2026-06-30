"""What does the ReefSet probe actually predict on CSE (Bora Bora) audio?

Diagnoses whether fish-call features are near-zero because (a) the threshold is
too high, or (b) Bora Bora soundscapes genuinely lack these specific call types.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from reefhealth.datasets.coral_sound_explorer import index_recordings
from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.models.reefset_probe import ReefSetProbe
from reefhealth.preprocessing.audio import load_segments

probe = ReefSetProbe.load()
backbone = SurfPerchBackbone(batch_size=16)

manifest = index_recordings()
# one file per site
for site in ["naturel", "passe", "touriste"]:
    row = manifest[manifest["site"] == site].iloc[0]
    audio = load_segments(row["path"])
    embs = np.stack([s.waveform_32k for s in audio.segments])
    embeddings, _ = backbone.embed_segments_batched(list(embs))

    proba = probe.predict_proba(embeddings)             # (N, 37)
    mean_p = proba.mean(axis=0)
    order = np.argsort(-mean_p)

    print(f"\n=== {site} | {row['filename']} | {len(audio.segments)} segs ===")
    print("Top-8 ReefSet classes (mean prob over segments):")
    for i in order[:8]:
        print(f"  {probe.classes[i]:24s} {mean_p[i]:.3f}")

    gp = probe.group_proba(embeddings)                  # (N, 10)
    from reefhealth.datasets.lamont2021 import FISH_SOUND_TYPES
    print("Lamont fish-call group probabilities (mean / max over segments):")
    for j, col in enumerate(FISH_SOUND_TYPES):
        print(f"  {col:12s} mean={gp[:,j].mean():.3f}  max={gp[:,j].max():.3f}")

    for thr in (0.5, 0.3, 0.2, 0.1):
        pres = (gp >= thr).astype(int)
        richness = pres.sum(axis=1).mean()
        n_any = (pres.sum(axis=1) > 0).mean()
        print(f"  thr={thr}: mean richness={richness:.2f}, "
              f"frac segs w/ any call={n_any:.2f}")
