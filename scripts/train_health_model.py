"""Comprehensive training pipeline for the index → health model.

Runs three phases:
  1. Feature ablation  — which feature engineering variant helps most?
  2. Model comparison  — best estimator on the winning feature set?
  3. Bootstrap CI      — honest uncertainty estimate for the winner
  4. Save best model   — deployable checkpoint

Usage
-----
    # Full benchmark (all estimators × all feature sets)
    python scripts/train_health_model.py

    # Quick test: only XGBoost and SVM, full feature set
    python scripts/train_health_model.py --estimators xgboost svm_rbf --feature-set full

    # Feature ablation only (SVM as reference estimator)
    python scripts/train_health_model.py --ablation-only

    # Skip feature ablation, run model comparison + save
    python scripts/train_health_model.py --skip-ablation --save-best

Scientific note
---------------
n=91 with 3 confounded sites means LOSO scores are PESSIMISTIC lower bounds.
Badi has only Healthy+Restored; Salisi has only Degraded; so every fold trains
without examples of at least one class. Report confidence intervals, not point
accuracy, and interpret Balanced Accuracy rather than raw accuracy.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from reefhealth.training.experiment import Experiment, FEATURE_SETS
from reefhealth.health.index_health import ESTIMATORS
from reefhealth.paths import FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("train")
FIG_DIR = FIGURES_DIR / "training"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--estimators", nargs="+", default=None,
                   choices=list(ESTIMATORS.keys()),
                   help="Estimators to benchmark. Default: all.")
    p.add_argument("--feature-set", default="full",
                   choices=FEATURE_SETS,
                   help="Feature set for model comparison. Default: full.")
    p.add_argument("--ablation-estimator", default="svm_rbf",
                   help="Reference estimator for feature ablation.")
    p.add_argument("--ablation-only", action="store_true",
                   help="Only run feature ablation, skip model comparison.")
    p.add_argument("--skip-ablation", action="store_true",
                   help="Skip feature ablation, go straight to model comparison.")
    p.add_argument("--save-best", action="store_true",
                   help="Fit + save best model after comparison.")
    p.add_argument("--bootstrap-n", type=int, default=1000,
                   help="Bootstrap resamples for CI. Default 1000.")
    p.add_argument("--out-dir", default="artifacts/experiments",
                   help="Experiment output directory.")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def plot_model_comparison(df: pd.DataFrame) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    order = df.sort_values("balanced_accuracy", ascending=False)["estimator"].tolist()
    palette = sns.color_palette("Set2", len(order))

    # Panel 1: Balanced Accuracy
    ax = axes[0]
    sns.barplot(data=df, x="estimator", y="balanced_accuracy",
                order=order, palette=palette, ax=ax)
    ax.axhline(1 / 3, color="gray", linestyle="--", linewidth=0.8, label="Random baseline (3-class)")
    ax.set_ylim(0, 1)
    ax.set_title("Balanced Accuracy (LOSO-CV)", fontsize=10)
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=20)
    ax.legend(fontsize=8)

    # Panel 2: Macro F1
    ax = axes[1]
    sns.barplot(data=df, x="estimator", y="macro_f1",
                order=order, palette=palette, ax=ax)
    ax.set_ylim(0, 1)
    ax.set_title("Macro F1 (LOSO-CV)", fontsize=10)
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=20)

    fig.suptitle(f"Model Comparison — Lamont 2021 LOSO-CV (n=91, 3 sites)\n"
                 f"feature_set={df['feature_set'].iloc[0]!r}  ⚠ scores are pessimistic lower bounds",
                 fontsize=9)
    fig.tight_layout()
    path = FIG_DIR / "model_comparison.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_feature_ablation(df: pd.DataFrame) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    if df.empty:
        return

    fig, ax = plt.subplots(figsize=(8, 4))
    order = df.sort_values("balanced_accuracy", ascending=False)["feature_set"].tolist()
    colors = sns.color_palette("Blues_r", len(order))
    bars = ax.barh(order, df.set_index("feature_set").loc[order, "balanced_accuracy"],
                   color=colors)
    ax.axvline(1 / 3, color="gray", linestyle="--", linewidth=0.8)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Balanced Accuracy (LOSO-CV)")
    ax.set_title(f"Feature Set Ablation — estimator: {df['estimator'].iloc[0]!r}\n"
                 f"n=91 Lamont recordings, 3-site LOSO", fontsize=9)
    for bar, val in zip(bars, df.set_index("feature_set").loc[order, "balanced_accuracy"]):
        ax.text(bar.get_width() + 0.01, bar.get_y() + bar.get_height() / 2,
                f"{val:.3f}", va="center", fontsize=9)
    fig.tight_layout()
    path = FIG_DIR / "feature_ablation.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_per_fold_breakdown(df_model: pd.DataFrame) -> None:
    """Show per-fold BA for each estimator to reveal site-specific patterns."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    if "per_fold_ba" not in df_model.columns:
        return

    rows = []
    for _, r in df_model.iterrows():
        folds = r.get("per_fold_ba", []) or []
        if isinstance(folds, str):
            import ast
            folds = ast.literal_eval(folds)
        for i, ba in enumerate(folds):
            rows.append({"estimator": r["estimator"], "fold": f"Fold {i+1}", "balanced_accuracy": ba})
    df_folds = pd.DataFrame(rows)

    if df_folds.empty:
        return

    fig, ax = plt.subplots(figsize=(10, 4))
    sns.stripplot(data=df_folds, x="estimator", y="balanced_accuracy",
                  hue="fold", dodge=True, jitter=False, ax=ax, size=8)
    ax.axhline(1 / 3, color="gray", linestyle="--", linewidth=0.8)
    ax.set_ylim(0, 1)
    ax.set_title("Per-fold Balanced Accuracy (each fold = one held-out site)", fontsize=9)
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout()
    path = FIG_DIR / "per_fold_breakdown.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def print_feature_importance(estimator_name: str, feature_set: str) -> None:
    """Print permutation-based feature importance for tree-based models."""
    from reefhealth.features.feature_engineering import feature_matrix_engineered
    from reefhealth.health.index_health import ESTIMATORS

    X, y, groups, fnames = feature_matrix_engineered(feature_set=feature_set)
    est = ESTIMATORS[estimator_name]()
    est.fit(X, y)

    # Only works for tree-based models with feature_importances_
    try:
        # XGBoost / RF / GB
        base_clf = est.named_steps["clf"]
        if hasattr(base_clf, "estimator"):
            base_clf = base_clf.estimator
        if hasattr(base_clf, "feature_importances_"):
            imp = base_clf.feature_importances_
            order = np.argsort(-imp)
            print("\nFeature importances:")
            for i in order:
                print(f"  {fnames[i]:30s}  {imp[i]:.4f}")
    except Exception:
        pass  # Non-tree models don't have feature_importances_


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    seed_everything(1337)
    ensure_output_dirs()
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    exp = Experiment(output_dir=args.out_dir)

    # ---- Phase 1: Feature ablation -------------------------------------
    df_ablation = pd.DataFrame()
    if not args.skip_ablation:
        log.info("Phase 1: Feature ablation (estimator=%s)", args.ablation_estimator)
        df_ablation = exp.run_feature_ablation(estimator_name=args.ablation_estimator)
        plot_feature_ablation(df_ablation)

        best_fset = df_ablation.iloc[0]["feature_set"] if not df_ablation.empty else "full"
        log.info("Best feature set from ablation: %s", best_fset)
    else:
        best_fset = args.feature_set

    if args.ablation_only:
        log.info("Ablation-only mode — done.")
        return

    # ---- Phase 2: Model comparison -------------------------------------
    fset = args.feature_set if args.skip_ablation else best_fset
    log.info("Phase 2: Model comparison (feature_set=%s)", fset)
    df_models = exp.run_model_comparison(
        feature_set=fset,
        estimator_names=args.estimators,
    )
    plot_model_comparison(df_models)
    plot_per_fold_breakdown(df_models)

    if df_models.empty:
        log.warning("No results — check estimator installation (xgboost, optuna).")
        return

    # ---- Phase 3: Bootstrap CI on winner --------------------------------
    best_row = df_models.iloc[0]
    best_est = best_row["estimator"]
    log.info("Phase 3: Bootstrap CI for winner: %s", best_est)
    try:
        pt, ci_lo, ci_hi = exp.bootstrap_ci(
            estimator_name=best_est,
            feature_set=fset,
            n_bootstrap=args.bootstrap_n,
        )
    except Exception as exc:
        log.warning("Bootstrap CI failed: %s", exc)

    # ---- Phase 4: Save best model ---------------------------------------
    if args.save_best:
        log.info("Phase 4: Saving best model")
        saved = exp.save_best_model(feature_set=fset)
        print(f"\nBest model saved → {saved}")

    print(f"\n{'='*65}")
    print("TRAINING COMPLETE")
    print(f"  Best estimator : {best_est}")
    print(f"  Feature set    : {fset}")
    print(f"  Balanced Acc   : {best_row['balanced_accuracy']:.3f}")
    print(f"  Macro F1       : {best_row['macro_f1']:.3f}")
    print(f"  Figures saved to: {FIG_DIR}")
    print(f"{'='*65}")


if __name__ == "__main__":
    main()
