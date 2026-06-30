"""Find the TRUE alignment between SurfPerch output columns and class names.

For each ReefSet true class, find which model output index lights up most.
If our _REEF_LABEL_NAMES order is correct, true class `bioph_knock` should peak
at the output index we assigned to bioph_knock. A consistent offset reveals an
off-by-one (all_reefs included/excluded differently); a scramble reveals the
output order differs from reef_label.csv entirely.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from reefhealth.datasets.reefset import index_clips, balanced_sample
from reefhealth.evaluation.reefset_validation import run_surfperch
from reefhealth.features.surfperch_features import _REEF_LABEL_NAMES, _LABEL_TO_IDX
from reefhealth.paths import SURFPERCH_REEF_LABELS

# Full CSV order (includes all_reefs at row 0)
csv_labels = [l.strip() for l in SURFPERCH_REEF_LABELS.read_text().splitlines() if l.strip()]
print(f"CSV labels: {len(csv_labels)} (first 3: {csv_labels[:3]})")
print(f"Our _REEF_LABEL_NAMES: {len(_REEF_LABEL_NAMES)} (first 3: {_REEF_LABEL_NAMES[:3]})")

# Sample + run
m = index_clips()
sample = balanced_sample(m, per_class=15, ambient_n=0, include_ambient=False)
pred = run_surfperch(sample, batch_size=32, verbose=False)

proba = pred.proba                       # (N, 38)
true_class = np.array(pred.true_class)

print(f"\nproba shape: {proba.shape}")
print(f"proba row sum (mean): {proba.sum(axis=1).mean():.4f}  "
      f"(softmax→~1.0, multilabel-sigmoid→varies)")
print(f"proba max per row (mean): {proba.max(axis=1).mean():.4f}")

# For each true class, mean activation across all 38 output columns → peak column
print(f"\n{'true_class':22s} {'peak_col':>8s}  {'csv[peak]':22s}  {'csv[peak+1]':22s}")
print("-" * 80)
offsets = []
for cls in sorted(set(true_class)):
    mask = true_class == cls
    mean_act = proba[mask].mean(axis=0)        # (38,)
    peak = int(np.argmax(mean_act))
    csv_at_peak = csv_labels[peak] if peak < len(csv_labels) else "?"
    csv_at_peak1 = csv_labels[peak + 1] if peak + 1 < len(csv_labels) else "?"
    # Where does THIS class sit in csv?
    csv_idx = csv_labels.index(cls) if cls in csv_labels else -1
    if csv_idx >= 0:
        offsets.append(csv_idx - peak)
    print(f"{cls:22s} {peak:8d}  {csv_at_peak:22s}  {csv_at_peak1:22s}")

if offsets:
    offs = np.array(offsets)
    print(f"\nOffset (csv_index - peak_col): "
          f"mode={np.bincount(offs - offs.min()).argmax() + offs.min()}, "
          f"mean={offs.mean():.2f}, unique={sorted(set(offs.tolist()))}")
    print("If offset is consistently +1 → model output INCLUDES all_reefs at col 0.")
    print("If offset is 0 → alignment correct, problem is elsewhere (input/scaling).")
