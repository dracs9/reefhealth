"""Diagnose what SurfPerch is actually outputting on a CSE recording.

Prints top-10 class probabilities for each 5-s segment of one file so we can
see whether the model is detecting any biophony at all, and at what levels.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from reefhealth.datasets.coral_sound_explorer import index_recordings
from reefhealth.models.backbones.surfperch import SurfPerchBackbone, reef_label_names
from reefhealth.preprocessing.audio import load_segments

# ---- pick first file from naturel ----------------------------------------
manifest = index_recordings()
row = manifest[manifest["site"] == "naturel"].iloc[0]
wav = row["path"]
print(f"File: {wav.name}")
print(f"Site: {row['site']}")

# ---- load + embed -----------------------------------------------------------
audio = load_segments(wav)
print(f"Segments: {len(audio.segments)} × 5 s  (native SR={audio.native_sr} Hz)")

backbone = SurfPerchBackbone(batch_size=4)
segments_32k = [s.waveform_32k for s in audio.segments]
embeddings, reef_logits = backbone.embed_segments_batched(segments_32k)

labels = reef_label_names()
proba = np.exp(reef_logits)   # log-softmax → probabilities

print(f"\nSurfPerch reef-label probabilities — shape {proba.shape}")
print(f"Labels count: {len(labels)}  (expected 38)")
print()

# Print mean probability over all segments, sorted descending
mean_p = proba.mean(axis=0)
order = np.argsort(-mean_p)
print("Mean probability across all segments (top 15):")
for i in order[:15]:
    bar = "█" * int(mean_p[i] * 200)
    print(f"  {labels[i]:30s}  {mean_p[i]:.4f}  {bar}")

print()
print(f"Biophony bucket (bioph + all bioph_*): {mean_p[[j for j,l in enumerate(labels) if l.startswith('bioph')]].sum():.4f}")
print(f"Geophony:                              {mean_p[[j for j,l in enumerate(labels) if l.startswith('geoph')]].sum():.4f}")
print(f"Anthropogenic:                         {mean_p[[j for j,l in enumerate(labels) if l.startswith('anthrop')]].sum():.4f}")

# Per-segment breakdown for first 3 segments
print("\nPer-segment top-3 classes (first 3 segments):")
for seg_i in range(min(3, len(audio.segments))):
    p = proba[seg_i]
    top = np.argsort(-p)[:3]
    offset = audio.segments[seg_i].offset_s
    print(f"  seg {seg_i} (t={offset:.0f}s): " +
          "  ".join(f"{labels[j]}={p[j]:.3f}" for j in top))

# Threshold analysis
print("\nCounts above threshold at various levels:")
for thresh in (0.30, 0.20, 0.15, 0.10, 0.05, 0.02, 0.01):
    n_any = (proba >= thresh).any(axis=1).sum()
    n_bioph = (proba[:, [j for j,l in enumerate(labels) if l.startswith("bioph_")]] >= thresh).any(axis=1).sum()
    print(f"  thresh={thresh:.2f}: segments with ANY class above={n_any}/{len(proba)}, "
          f"with specific bioph above={n_bioph}/{len(proba)}")
