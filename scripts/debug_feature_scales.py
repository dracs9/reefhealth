"""Compare Lamont ACI/SPL values against what we compute on CSE audio.

This tells us the exact scale gap between training features and inference features.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from reefhealth.datasets.lamont2021 import acoustic_feature_table
from reefhealth.datasets.coral_sound_explorer import index_recordings
from reefhealth.features.ecoacoustic_indices import compute_lamont_indices
from reefhealth.preprocessing.audio import load_segments
from reefhealth.paths import LAMONT_XLSX

# ---- Lamont training-set feature distributions ------------------------------
print("=" * 60)
print("LAMONT TRAINING FEATURES (from xlsx)")
print("=" * 60)
df_lamont = acoustic_feature_table(LAMONT_XLSX)
for col in ("ACI_LF", "ACI_HF", "SPL_LF", "SPL_HF", "Phonic richness"):
    s = df_lamont[col]
    print(f"  {col:20s}  min={s.min():.1f}  mean={s.mean():.1f}  max={s.max():.1f}  std={s.std():.1f}")

# ---- CSE computed features --------------------------------------------------
print()
print("=" * 60)
print("CSE COMPUTED FEATURES (our ACI/SPL implementation)")
print("=" * 60)
manifest = index_recordings()
cse_rows = []
for _, row in manifest.head(9).iterrows():
    audio = load_segments(row["path"])
    for seg in audio.segments:
        idx = compute_lamont_indices(seg.waveform_native, seg.native_sr)
        idx["site"] = row["site"]
        cse_rows.append(idx)

df_cse = pd.DataFrame(cse_rows)
for col in ("ACI_LF", "ACI_HF", "SPL_LF", "SPL_HF"):
    s = df_cse[col]
    print(f"  {col:20s}  min={s.min():.1f}  mean={s.mean():.1f}  max={s.max():.1f}  std={s.std():.1f}")

# ---- Scale ratio --------------------------------------------------------------
print()
print("=" * 60)
print("SCALE RATIO (Lamont mean / CSE mean)")
print("=" * 60)
lamont_means = df_lamont[["ACI_LF", "ACI_HF"]].mean()
cse_means    = df_cse[["ACI_LF", "ACI_HF"]].mean()
for col in ("ACI_LF", "ACI_HF"):
    ratio = lamont_means[col] / cse_means[col] if cse_means[col] != 0 else float("inf")
    print(f"  {col}: Lamont_mean={lamont_means[col]:.1f}  CSE_mean={cse_means[col]:.1f}  ratio={ratio:.1f}×")
