"""Experiment framework for systematic model comparison.

Runs the LOSO-CV benchmark across:
  - All estimators (RF / GB / SVM / LR / XGBoost / MLP)
  - All feature engineering variants (base / ratio / log / full)
  - Optional: Optuna hyperparameter search inside each training fold

Results are saved to CSV + printed in ranked tables. Bootstrap confidence
intervals are computed for the winning estimator.

Usage
-----
    from reefhealth.training.experiment import Experiment
    exp = Experiment(output_dir="artifacts/experiments")
    exp.run_feature_ablation()
    exp.run_model_comparison(feature_set="full")
    exp.bootstrap_ci(estimator_name="xgboost", feature_set="full")
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from reefhealth.features.feature_engineering import feature_matrix_engineered
from reefhealth.health.index_health import ESTIMATORS, CLASS_NAMES, benchmark_all_estimators
from reefhealth.evaluation.grouped_cv import run_loso_cv, LOSOResult
from reefhealth.paths import LAMONT_XLSX, CHECKPOINTS_DIR
from reefhealth.utils.logging import get_logger

log = get_logger("experiment")

FEATURE_SETS = ["base", "ratio", "log", "full", "ratio_only"]


@dataclass
class ExperimentResult:
    estimator: str
    feature_set: str
    balanced_accuracy: float
    macro_f1: float
    n_samples: int
    n_features: int
    duration_s: float
    per_fold_ba: list[float]
    ci_low: Optional[float] = None    # bootstrap 95% CI lower
    ci_high: Optional[float] = None   # bootstrap 95% CI upper


class Experiment:
    """Orchestrates systematic model + feature comparison experiments.

    Parameters
    ----------
    output_dir:
        Directory where CSV logs and checkpoints are saved.
    lamont_path:
        Path to the Lamont xlsx. Defaults to LAMONT_XLSX.
    """

    def __init__(
        self,
        output_dir: Path | str = "artifacts/experiments",
        lamont_path: Optional[Path] = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.lamont_path = lamont_path or LAMONT_XLSX
        self.results: list[ExperimentResult] = []

    # ------------------------------------------------------------------ #
    # Feature ablation study
    # ------------------------------------------------------------------ #
    def run_feature_ablation(
        self,
        estimator_name: str = "svm_rbf",
    ) -> pd.DataFrame:
        """Compare feature sets using one estimator.

        Answers: do ratio features and log-ACI transforms help?
        """
        log.info("Feature ablation — estimator=%s", estimator_name)
        rows = []

        for fset in FEATURE_SETS:
            log.info("  feature_set=%s", fset)
            t0 = time.perf_counter()
            try:
                X, y, groups, fnames = feature_matrix_engineered(
                    self.lamont_path, feature_set=fset
                )
                est = ESTIMATORS[estimator_name]()
                result = run_loso_cv(est, X, y, groups, CLASS_NAMES)
                duration = time.perf_counter() - t0
                er = ExperimentResult(
                    estimator=estimator_name,
                    feature_set=fset,
                    balanced_accuracy=result.balanced_accuracy,
                    macro_f1=result.macro_f1,
                    n_samples=len(X),
                    n_features=len(fnames),
                    duration_s=round(duration, 2),
                    per_fold_ba=[f.balanced_accuracy for f in result.folds],
                )
                self.results.append(er)
                rows.append(er)
            except Exception as exc:
                log.warning("  FAILED %s/%s: %s", estimator_name, fset, exc)

        df = self._to_df(rows)
        self._save_results(df, "feature_ablation")
        self._print_table(df, title=f"Feature ablation ({estimator_name})")
        return df

    # ------------------------------------------------------------------ #
    # Model comparison
    # ------------------------------------------------------------------ #
    def run_model_comparison(
        self,
        feature_set: str = "full",
        estimator_names: Optional[list[str]] = None,
    ) -> pd.DataFrame:
        """Compare all estimators on a fixed feature set."""
        names = estimator_names or list(ESTIMATORS.keys())
        log.info("Model comparison — feature_set=%s  estimators=%s", feature_set, names)
        rows = []

        for name in names:
            if name not in ESTIMATORS:
                log.warning("  unknown estimator %s, skipping", name)
                continue
            log.info("  estimator=%s", name)
            t0 = time.perf_counter()
            try:
                X, y, groups, fnames = feature_matrix_engineered(
                    self.lamont_path, feature_set=feature_set
                )
                est = ESTIMATORS[name]()
                result = run_loso_cv(est, X, y, groups, CLASS_NAMES)
                duration = time.perf_counter() - t0
                er = ExperimentResult(
                    estimator=name,
                    feature_set=feature_set,
                    balanced_accuracy=result.balanced_accuracy,
                    macro_f1=result.macro_f1,
                    n_samples=len(X),
                    n_features=len(fnames),
                    duration_s=round(duration, 2),
                    per_fold_ba=[f.balanced_accuracy for f in result.folds],
                )
                self.results.append(er)
                rows.append(er)
            except Exception as exc:
                log.warning("  FAILED %s: %s", name, exc)

        df = self._to_df(rows)
        self._save_results(df, "model_comparison")
        self._print_table(df, title=f"Model comparison (feature_set={feature_set!r})")
        return df

    # ------------------------------------------------------------------ #
    # Bootstrap CI
    # ------------------------------------------------------------------ #
    def bootstrap_ci(
        self,
        estimator_name: str = "xgboost",
        feature_set: str = "full",
        n_bootstrap: int = 1000,
        confidence: float = 0.95,
        seed: int = 1337,
    ) -> tuple[float, float, float]:
        """Estimate confidence interval for LOSO balanced accuracy via bootstrap.

        Resamples the per-fold predictions (not re-fits) to estimate
        variability. Appropriate for our small n=91 dataset.

        Returns
        -------
        (point_estimate, ci_low, ci_high)
        """
        log.info("Bootstrap CI: estimator=%s feature_set=%s n_bootstrap=%d",
                 estimator_name, feature_set, n_bootstrap)

        X, y, groups, fnames = feature_matrix_engineered(
            self.lamont_path, feature_set=feature_set
        )
        est = ESTIMATORS[estimator_name]()
        result = run_loso_cv(est, X, y, groups, CLASS_NAMES)

        # Pool all LOSO predictions
        y_true = result.y_true_all
        y_pred = result.y_pred_all
        n = len(y_true)

        rng = np.random.default_rng(seed)
        boot_scores = []
        for _ in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            yt, yp = y_true[idx], y_pred[idx]
            from sklearn.metrics import balanced_accuracy_score
            try:
                ba = balanced_accuracy_score(yt, yp)
                boot_scores.append(ba)
            except Exception:
                pass

        alpha = 1.0 - confidence
        ci_low  = float(np.percentile(boot_scores, 100 * alpha / 2))
        ci_high = float(np.percentile(boot_scores, 100 * (1 - alpha / 2)))
        point   = result.balanced_accuracy

        print(f"\nBootstrap CI ({confidence:.0%}, n_bootstrap={n_bootstrap})")
        print(f"  Estimator   : {estimator_name} / feature_set={feature_set!r}")
        print(f"  Balanced Acc: {point:.3f}  [{ci_low:.3f}, {ci_high:.3f}]")
        print(f"  (n={n}, 3 LOSO folds, confounded site design)")

        return point, ci_low, ci_high

    # ------------------------------------------------------------------ #
    # Save best model
    # ------------------------------------------------------------------ #
    def save_best_model(
        self,
        feature_set: str = "full",
    ) -> Path:
        """Fit and save the best estimator (highest LOSO balanced accuracy)."""
        if not self.results:
            raise RuntimeError("No results yet. Run run_model_comparison() first.")

        best = max(self.results, key=lambda r: r.balanced_accuracy)
        log.info("Best: %s (feature_set=%s, BA=%.3f)",
                 best.estimator, best.feature_set, best.balanced_accuracy)

        from reefhealth.health.index_health import ReefHealthEstimator
        est = ReefHealthEstimator(
            estimator_name=best.estimator,
            feature_set=best.feature_set,
        )
        est.fit_with_loso_cv(self.lamont_path)
        path = est.save(
            CHECKPOINTS_DIR / f"index_health_{best.estimator}_{best.feature_set}.pkl"
        )
        log.info("Saved → %s", path)
        return path

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _to_df(rows: list[ExperimentResult]) -> pd.DataFrame:
        df = pd.DataFrame([asdict(r) for r in rows])
        if not df.empty:
            df = df.sort_values("balanced_accuracy", ascending=False)
        return df

    def _save_results(self, df: pd.DataFrame, tag: str) -> None:
        path = self.output_dir / f"{tag}.csv"
        df.drop(columns=["per_fold_ba"], errors="ignore").to_csv(path, index=False)
        log.info("Results saved → %s", path)

    @staticmethod
    def _print_table(df: pd.DataFrame, title: str = "") -> None:
        print(f"\n{'='*65}")
        if title:
            print(title)
            print("-" * 65)
        display = df[["estimator", "feature_set", "balanced_accuracy",
                       "macro_f1", "n_features"]].copy()
        display["balanced_accuracy"] = display["balanced_accuracy"].round(3)
        display["macro_f1"] = display["macro_f1"].round(3)
        print(display.to_string(index=False))
        print("=" * 65)
        print("Lower bound: confounded LOSO design (Badi=H/R only; Salisi=D only)")
