"""Index → health model: the core of the ecological health estimation layer.

Architecture
------------
Input  : ecoacoustic indices + fish-call presence (15 features from Lamont 2021)
Output : (a) habitat class — Degraded / Restored / Healthy
         (b) continuous Reef Health Score 0–100

The score uses the ordinal expected-value formula:

    score = 100 × (0·P(Degraded) + 0.5·P(Restored) + 1.0·P(Healthy))
          = 100 × (0.5·P(Restored) + P(Healthy))

This preserves the ordinal structure (Degraded < Restored < Healthy as
steps along a recovery continuum) without assuming equal spacing.

Evaluation
----------
ONLY leave-one-site-out CV is reported (see evaluation.grouped_cv). The site×
habitat confound (Badi=Healthy+Restored only; Salisi=Degraded only) means LOSO
scores are pessimistic lower bounds; they are the honest ones.

Model selection
---------------
We fit four estimators and report all of them to support ablation:
  1. RandomForest         — non-parametric ensemble; good feature importance
  2. GradientBoosting     — boosted ensemble; often best on tabular/small n
  3. SVM-RBF              — kernel method; strong for small-n, high-dim
  4. LogisticRegression   — linear baseline; well-calibrated probabilities

All use CalibratedClassifierCV (isotonic regression) to produce reliable
probabilities for the health score, which is critical — an uncalibrated 0.9
from an SVM is meaningless as a "90% healthy" reading.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from reefhealth.datasets.lamont2021 import (
    feature_matrix,
    ACOUSTIC_INDEX_COLS,
    FISH_SOUND_TYPES,
    HABITAT_ORDER,
)
from reefhealth.evaluation.grouped_cv import LOSOResult, run_loso_cv
from reefhealth.paths import CHECKPOINTS_DIR

CLASS_NAMES: tuple[str, ...] = tuple(HABITAT_ORDER)   # Degraded, Restored, Healthy
N_CLASSES = len(CLASS_NAMES)

# Ordinal weights for the 0-100 health score
_ORDINAL_WEIGHTS = np.array([0.0, 0.5, 1.0], dtype=np.float32)


def health_score_from_proba(proba: np.ndarray) -> np.ndarray:
    """Convert (N, 3) calibrated probabilities to a 0-100 health score.

    Score = 100 × (0·P(Deg) + 0.5·P(Res) + 1.0·P(Hlt))
    """
    if proba.ndim == 1:
        proba = proba[np.newaxis]
    return (100.0 * (proba @ _ORDINAL_WEIGHTS)).astype(np.float32)


# ---------------------------------------------------------------------------
# Estimator factory
# ---------------------------------------------------------------------------
def _make_rf() -> Pipeline:
    """Random Forest + StandardScaler (RF is scale-invariant but pipe is consistent)."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(
            RandomForestClassifier(n_estimators=300, max_depth=None,
                                   min_samples_leaf=2, class_weight="balanced",
                                   random_state=1337),
            method="isotonic", cv=2,
        )),
    ])


def _make_gb() -> Pipeline:
    """Gradient Boosting — often best on small tabular datasets."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(
            GradientBoostingClassifier(n_estimators=200, max_depth=3,
                                       learning_rate=0.05, subsample=0.8,
                                       random_state=1337),
            method="isotonic", cv=2,
        )),
    ])


def _make_svm() -> Pipeline:
    """SVM with RBF kernel — typically strong for small n, dense features."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(
            SVC(kernel="rbf", C=1.0, gamma="scale",
                class_weight="balanced", probability=False,
                random_state=1337),
            method="isotonic", cv=2,
        )),
    ])


def _make_lr() -> Pipeline:
    """Logistic Regression — linear baseline; probabilities are well-calibrated."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(C=0.5, max_iter=2000, class_weight="balanced",
                                   solver="lbfgs", random_state=1337)),
    ])


ESTIMATORS: dict[str, callable] = {
    "random_forest": _make_rf,
    "gradient_boosting": _make_gb,
    "svm_rbf": _make_svm,
    "logistic_regression": _make_lr,
}


# ---------------------------------------------------------------------------
# Main class
# ---------------------------------------------------------------------------
@dataclass
class ReefHealthEstimator:
    """Fit, evaluate, and deploy the index → health model.

    Parameters
    ----------
    estimator_name:
        One of the keys in ESTIMATORS. Default "svm_rbf" — strongest on small n.
    feature_names:
        Feature column names in the order they appear in X. Set automatically
        by ``fit()``.
    """

    estimator_name: str = "svm_rbf"
    feature_names: Optional[list[str]] = None

    _pipeline: Optional[Pipeline] = None
    _loso_result: Optional[LOSOResult] = None

    # ------------------------------------------------------------------ #
    # Fit / CV
    # ------------------------------------------------------------------ #
    def fit_with_loso_cv(
        self,
        lamont_path: Optional[Path] = None,
    ) -> LOSOResult:
        """Fit the model via LOSO-CV on the Lamont ground-truth data.

        Returns the full LOSOResult (per-fold metrics, pooled confusion matrix,
        classification report). Also stores the result in ``self._loso_result``.

        After CV, re-fits on the full dataset so the estimator is deployable.
        """
        X, y, groups, feature_names = (
            feature_matrix(lamont_path) if lamont_path else feature_matrix()
        )
        self.feature_names = feature_names

        print(f"\n{'='*60}")
        print(f"Index → Health Model: {self.estimator_name}")
        print(f"  n_samples={len(X)}  n_features={X.shape[1]}")
        print(f"  groups (sites): {sorted(set(groups.tolist()))}")
        print(f"  class balance : {dict(zip(*np.unique(y, return_counts=True)))}")
        print(f"{'='*60}\n")

        estimator = ESTIMATORS[self.estimator_name]()
        result = run_loso_cv(estimator, X, y, groups, CLASS_NAMES)
        self._loso_result = result

        # Re-fit on full data for deployment
        self._pipeline = ESTIMATORS[self.estimator_name]()
        self._pipeline.fit(X, y)

        return result

    # ------------------------------------------------------------------ #
    # Inference
    # ------------------------------------------------------------------ #
    def predict(self, X: np.ndarray) -> np.ndarray:
        """Predict habitat class (int codes 0/1/2) for feature matrix X."""
        self._require_fitted()
        return self._pipeline.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Calibrated class probabilities — shape (N, 3)."""
        self._require_fitted()
        return self._pipeline.predict_proba(X)

    def predict_health_score(self, X: np.ndarray) -> np.ndarray:
        """Reef Health Score 0–100 per sample — shape (N,)."""
        return health_score_from_proba(self.predict_proba(X))

    def predict_full(self, X: np.ndarray) -> pd.DataFrame:
        """Return a DataFrame with class, proba columns, and health score."""
        self._require_fitted()
        proba = self.predict_proba(X)
        pred_cls = self.predict(X)
        scores = health_score_from_proba(proba)
        df = pd.DataFrame(proba, columns=[f"P({c})" for c in CLASS_NAMES])
        df["predicted_class"] = [CLASS_NAMES[c] for c in pred_cls]
        df["health_score"] = scores.round(1)
        return df

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def save(self, path: Optional[Path] = None) -> Path:
        path = Path(path) if path else CHECKPOINTS_DIR / f"index_health_{self.estimator_name}.pkl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            pickle.dump(self, fh)
        return path

    @classmethod
    def load(cls, path: Path) -> "ReefHealthEstimator":
        with open(path, "rb") as fh:
            obj = pickle.load(fh)
        if not isinstance(obj, cls):
            raise TypeError(f"Expected ReefHealthEstimator, got {type(obj)}")
        return obj

    def _require_fitted(self) -> None:
        if self._pipeline is None:
            raise RuntimeError(
                "Model not fitted. Call fit_with_loso_cv() first, "
                "or load a saved estimator."
            )


# ---------------------------------------------------------------------------
# Convenience: benchmark all estimators
# ---------------------------------------------------------------------------
def benchmark_all_estimators(
    lamont_path: Optional[Path] = None,
) -> dict[str, LOSOResult]:
    """Run LOSO-CV for all four estimators and return a results dict.

    Use this to select the best estimator for the deployment pipeline.
    """
    X, y, groups, feature_names = (
        feature_matrix(lamont_path) if lamont_path else feature_matrix()
    )

    results: dict[str, LOSOResult] = {}
    print(f"\n{'='*60}")
    print("Benchmarking all estimators (LOSO-CV on Lamont 2021)")
    print(f"  n={len(X)}  features={len(feature_names)}  sites={sorted(set(groups))}")
    print(f"{'='*60}")

    for name, factory in ESTIMATORS.items():
        print(f"\n--- {name} ---")
        est = factory()
        result = run_loso_cv(est, X, y, groups, CLASS_NAMES)
        result.print_summary()
        results[name] = result

    print("\n=== SUMMARY ===")
    summary_rows = []
    for name, res in results.items():
        summary_rows.append({
            "estimator": name,
            "balanced_acc": round(res.balanced_accuracy, 3),
            "macro_f1": round(res.macro_f1, 3),
        })
    df = pd.DataFrame(summary_rows).sort_values("balanced_acc", ascending=False)
    print(df.to_string(index=False))
    print("\nNote: n=91, 3 sites, confounded design — scores are lower bounds.\n"
          "Badi (Healthy+Restored only) and Salisi (Degraded only) make LOSO hard.\n")

    return results
