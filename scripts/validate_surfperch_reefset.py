"""Validate & calibrate the SurfPerch fish-call detector on ReefSet.

Phases:
  1. Sample balanced clips per class (+ ambient negatives)
  2. Run SurfPerch → top-1/3/5 accuracy (integration sanity check)
  3. Per-class detection report (which classes work, which don't)
  4. Threshold calibration for the 10 Lamont fish-call groups
  5. Save calibrated thresholds → artifacts/surfperch_thresholds.json
  6. Plots: confusion-style per-class accuracy + threshold separation

Usage
-----
    python scripts/validate_surfperch_reefset.py --per-class 80 --ambient-n 300
    python scripts/validate_surfperch_reefset.py --quick   # 20/class, fast
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from reefhealth.datasets.reefset import index_clips, balanced_sample
from reefhealth.evaluation.reefset_validation import (
    run_surfperch, per_class_topk,
    calibrate_group_thresholds, summarize, _group_proba,
    _group_member_labels,
)
from reefhealth.paths import ARTIFACTS_ROOT, FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("validate")
FIG_DIR = FIGURES_DIR / "reefset_validation"
THRESH_PATH = ARTIFACTS_ROOT / "surfperch_thresholds.json"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--per-class", type=int, default=80,
                   help="Clips sampled per sound class. Default 80.")
    p.add_argument("--ambient-n", type=int, default=300,
                   help="Ambient negative clips for calibration. Default 300.")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--quick", action="store_true",
                   help="Fast mode: 20 clips/class, 100 ambient.")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def plot_per_class_accuracy(df_pc: pd.DataFrame) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, max(6, 0.28 * len(df_pc))))
    colors = ["#d62728" if v < 0.5 else "#ff7f0e" if v < 0.8 else "#2ca02c"
              for v in df_pc["top1_acc"]]
    ax.barh(df_pc["sound_class"], df_pc["top1_acc"], color=colors)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Top-1 accuracy")
    ax.axvline(0.5, color="gray", linestyle="--", linewidth=0.8)
    ax.set_title("SurfPerch per-class top-1 accuracy on ReefSet\n"
                 "(green ≥0.8, orange 0.5–0.8, red <0.5)", fontsize=10)
    for i, (v, s) in enumerate(zip(df_pc["top1_acc"], df_pc["support"])):
        ax.text(v + 0.01, i, f"{v:.2f} (n={s})", va="center", fontsize=7)
    fig.tight_layout()
    path = FIG_DIR / "per_class_accuracy.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_threshold_separation(pred, report: pd.DataFrame) -> None:
    """For each Lamont group, plot positive vs negative group-probability dist."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    groups = report["group"].tolist()
    n = len(groups)
    ncol = 5
    nrow = int(np.ceil(n / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3 * ncol, 2.6 * nrow))
    axes = np.atleast_1d(axes).ravel()

    true_class = np.array(pred.true_class)
    # Index once, not twice per panel.
    indexed = report.set_index("group")
    best_threshold = indexed["best_threshold"].to_dict()
    best_f1 = indexed["best_f1"].to_dict()

    for ax, group in zip(axes, groups):
        members = _group_member_labels(group)
        gp = _group_proba(pred.proba, group)
        is_pos = np.array([c in members for c in true_class])
        thr = float(best_threshold[group])

        ax.hist(gp[~is_pos], bins=30, range=(0, 1), alpha=0.5,
                color="#888", label="neg", density=True)
        ax.hist(gp[is_pos], bins=30, range=(0, 1), alpha=0.6,
                color="#2ca02c", label="pos", density=True)
        ax.axvline(thr, color="#d62728", linestyle="--", linewidth=1.2)
        f1 = float(best_f1[group])
        ax.set_title(f"{group}\nthr={thr:.3f} F1={f1:.2f}", fontsize=8)
        ax.set_yticks([])
        ax.tick_params(labelsize=7)

    for ax in axes[n:]:
        ax.axis("off")
    axes[0].legend(fontsize=7)
    fig.suptitle("Threshold calibration per Lamont fish-call group\n"
                 "red dashed = best-F1 threshold; green=positive clips, grey=negatives",
                 fontsize=10)
    fig.tight_layout()
    path = FIG_DIR / "threshold_calibration.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    seed_everything(1337)
    ensure_output_dirs()
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    per_class = 20 if args.quick else args.per_class
    ambient_n = 100 if args.quick else args.ambient_n

    # ---- Phase 1: sample ------------------------------------------------
    log.info("Indexing ReefSet clips …")
    manifest = index_clips()
    log.info("Total clips: %d across %d classes",
             len(manifest), manifest["sound_class"].nunique())

    sample = balanced_sample(manifest, per_class=per_class,
                             ambient_n=ambient_n, include_ambient=True)
    log.info("Sampled %d clips (per_class=%d, ambient_n=%d)",
             len(sample), per_class, ambient_n)

    # ---- Phase 2: run SurfPerch ----------------------------------------
    pred = run_surfperch(sample, batch_size=args.batch_size)

    summary = summarize(pred)
    print(f"\n{'='*60}")
    print("SURFPERCH INTEGRATION CHECK (top-k accuracy on ReefSet)")
    print(f"{'='*60}")
    for k, v in summary.items():
        print(f"  {k:15s}: {v}")
    print("  Interpretation: top-1 >0.6 ⇒ integration correct (model was")
    print("  trained on ReefSet). Near-zero ⇒ label-order/conversion bug.")

    # ---- Phase 3: per-class report -------------------------------------
    df_pc = per_class_topk(pred, k=1)
    print(f"\n{'='*60}")
    print("PER-CLASS TOP-1 ACCURACY (worst first)")
    print(f"{'='*60}")
    print(df_pc.to_string(index=False))
    df_pc.to_csv(FIG_DIR / "per_class_accuracy.csv", index=False)
    plot_per_class_accuracy(df_pc)

    # ---- Phase 4: threshold calibration --------------------------------
    report, thresholds = calibrate_group_thresholds(pred)
    print(f"\n{'='*60}")
    print("LAMONT FISH-CALL GROUP THRESHOLD CALIBRATION")
    print(f"{'='*60}")
    print(report.to_string(index=False))
    plot_threshold_separation(pred, report)

    # ---- Phase 5: save thresholds --------------------------------------
    out = {
        "thresholds": thresholds,
        "default_threshold": float(np.median(list(thresholds.values())))
                              if thresholds else 0.15,
        "topk_summary": summary,
        "n_calibration_clips": len(sample),
    }
    THRESH_PATH.write_text(json.dumps(out, indent=2))
    log.info("Saved calibrated thresholds → %s", THRESH_PATH)

    print(f"\n{'='*60}")
    print("DONE")
    print(f"  Calibrated thresholds → {THRESH_PATH}")
    print(f"  Median threshold      : {out['default_threshold']:.4f}")
    print(f"  Figures               → {FIG_DIR}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
