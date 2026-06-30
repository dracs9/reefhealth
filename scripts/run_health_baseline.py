"""Run the full Lamont EDA + index → health baseline.

Steps:
  1. EDA: statistical tests, figures saved to artifacts/figures/lamont_eda/
  2. Benchmark all four estimators via LOSO-CV
  3. Fit best estimator on full dataset + save checkpoint
  4. Print Reef Health Score examples on held-out predictions

Usage:
    python scripts/run_health_baseline.py
    python scripts/run_health_baseline.py --no-figures
    python scripts/run_health_baseline.py --estimator svm_rbf
"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

import matplotlib
matplotlib.use("Agg")          # headless: saves files without a display

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from reefhealth.health.eda import run_full_eda, FIG_DIR
from reefhealth.health.index_health import (
    ReefHealthEstimator,
    benchmark_all_estimators,
    CLASS_NAMES,
    health_score_from_proba,
)
from reefhealth.paths import FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import seed_everything, get_logger

log = get_logger("health_baseline")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--no-figures", action="store_true")
    p.add_argument("--estimator", default=None,
                   help="Only run this estimator (skip benchmark).")
    p.add_argument("--save-model", action="store_true", default=True)
    return p.parse_args()


def plot_confusion_matrix(result, name: str, out_dir: Path) -> None:
    """Save a confusion matrix heatmap for a LOSO result."""
    cm = result.confusion_matrix
    fig, ax = plt.subplots(figsize=(5, 4))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues",
                xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES,
                ax=ax, cbar=False)
    ax.set_xlabel("Predicted", fontsize=10)
    ax.set_ylabel("True", fontsize=10)
    ba = result.balanced_accuracy
    mf = result.macro_f1
    ax.set_title(f"{name}\nLOSO-CV  Bal.Acc={ba:.3f}  MacroF1={mf:.3f}", fontsize=10)
    fig.tight_layout()
    out_path = out_dir / f"cm_{name}.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved confusion matrix → %s", out_path)


def plot_health_score_distribution(result, name: str, out_dir: Path) -> None:
    """Violin plot of the 0-100 health score by true habitat class."""
    scores = health_score_from_proba(result.y_proba_all)
    df = pd.DataFrame({
        "Health Score": scores,
        "True Habitat": [CLASS_NAMES[y] for y in result.y_true_all],
    })
    order = list(CLASS_NAMES)
    colors = {"Degraded": "#d62728", "Restored": "#ff7f0e", "Healthy": "#2ca02c"}

    fig, ax = plt.subplots(figsize=(6, 4.5))
    sns.violinplot(data=df, x="True Habitat", y="Health Score", order=order,
                   palette=colors, inner="box", ax=ax, cut=0)
    ax.axhline(33, color="gray", linestyle="--", linewidth=0.8, alpha=0.6)
    ax.axhline(66, color="gray", linestyle="--", linewidth=0.8, alpha=0.6)
    ax.set_ylim(0, 100)
    ax.set_title(f"Reef Health Score by True Habitat ({name} · LOSO-CV)", fontsize=10)
    ax.set_ylabel("Health Score (0–100)", fontsize=9)
    ax.set_xlabel("")
    fig.tight_layout()
    out_path = out_dir / f"health_score_dist_{name}.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved health score distribution → %s", out_path)


def plot_benchmark_summary(benchmark: dict, out_dir: Path) -> None:
    """Bar chart comparing all estimators on balanced accuracy and macro F1."""
    rows = [
        {"Estimator": k,
         "Balanced Accuracy": v.balanced_accuracy,
         "Macro F1": v.macro_f1}
        for k, v in benchmark.items()
    ]
    df = pd.DataFrame(rows).melt(id_vars="Estimator",
                                  var_name="Metric", value_name="Score")

    fig, ax = plt.subplots(figsize=(8, 4))
    sns.barplot(data=df, x="Estimator", y="Score", hue="Metric",
                palette=["#4878cf", "#6acc65"], ax=ax)
    ax.set_ylim(0, 1)
    ax.axhline(1 / 3, color="red", linestyle="--", linewidth=0.9, label="Random (3-class)")
    ax.set_title("Estimator Benchmark — LOSO-CV on Lamont 2021 (n=91)", fontsize=10)
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=15)
    ax.legend(fontsize=8)
    fig.tight_layout()
    out_path = out_dir / "benchmark_summary.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved benchmark summary → %s", out_path)


def main() -> None:
    args = parse_args()
    seed_everything(1337)
    ensure_output_dirs()
    fig_dir = FIG_DIR
    fig_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # 1. EDA
    # ------------------------------------------------------------------ #
    log.info("Running EDA …")
    eda_out = run_full_eda(save_figures=not args.no_figures)

    # ------------------------------------------------------------------ #
    # 2. Benchmark (or single estimator)
    # ------------------------------------------------------------------ #
    if args.estimator:
        log.info("Fitting single estimator: %s", args.estimator)
        est = ReefHealthEstimator(estimator_name=args.estimator)
        result = est.fit_with_loso_cv()
        result.print_summary()
        benchmark = {args.estimator: result}
        best_name = args.estimator
    else:
        benchmark = benchmark_all_estimators()
        best_name = max(benchmark, key=lambda k: benchmark[k].balanced_accuracy)
        log.info("Best estimator by balanced accuracy: %s", best_name)

    # ------------------------------------------------------------------ #
    # 3. Figures
    # ------------------------------------------------------------------ #
    if not args.no_figures:
        for name, res in benchmark.items():
            plot_confusion_matrix(res, name, fig_dir)
            plot_health_score_distribution(res, name, fig_dir)
        if len(benchmark) > 1:
            plot_benchmark_summary(benchmark, fig_dir)

    # ------------------------------------------------------------------ #
    # 4. Save best model
    # ------------------------------------------------------------------ #
    if args.save_model:
        log.info("Re-fitting best estimator (%s) on full dataset …", best_name)
        final = ReefHealthEstimator(estimator_name=best_name)
        final.fit_with_loso_cv()
        ckpt_path = final.save()
        log.info("Checkpoint saved → %s", ckpt_path)

    # ------------------------------------------------------------------ #
    # 5. Health score examples from LOSO held-out predictions
    # ------------------------------------------------------------------ #
    best_result = benchmark[best_name]
    scores = health_score_from_proba(best_result.y_proba_all)
    print("\n=== Sample Reef Health Scores (LOSO held-out) ===")
    df_ex = pd.DataFrame({
        "True habitat": [CLASS_NAMES[y] for y in best_result.y_true_all],
        "Predicted":    [CLASS_NAMES[y] for y in best_result.y_pred_all],
        "Health Score": scores.round(1),
        "P(Degraded)": best_result.y_proba_all[:, 0].round(3),
        "P(Restored)": best_result.y_proba_all[:, 1].round(3),
        "P(Healthy)":  best_result.y_proba_all[:, 2].round(3),
    })
    print(df_ex.to_string(index=False))

    print(f"\n=== Mean health scores by true habitat ===")
    print(df_ex.groupby("True habitat")["Health Score"].agg(["mean","std","min","max"]).round(1).to_string())
    print(f"\nFigures: {fig_dir}")


if __name__ == "__main__":
    main()
