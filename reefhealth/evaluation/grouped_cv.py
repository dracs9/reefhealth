"""Leave-One-Site-Out cross-validation utilities.

Design note — why LOSO is mandatory here
-----------------------------------------
The Lamont 2021 dataset has n=91 recordings across 3 sites. A random train/test
split would leak acoustic signatures that are site-specific (reverberation,
hydrophone placement, local noise floor). LOSO-CV tests whether the model
generalises to *unseen sites*, which is the scientifically honest question for
any field-deployable reef health estimator.

Known limitation: the site×habitat design is confounded:
  * Badi     → only Healthy + Restored   (no Degraded)
  * Bontosua → all three classes
  * Salisi   → only Degraded             (no Healthy, no Restored)

This means LOSO-CV trains on incomplete class representation in 2 of 3 folds.
Results should therefore be interpreted as a lower bound on generalisation, and
reported with explicit per-fold breakdown rather than just the aggregate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import GroupKFold


@dataclass
class LOSOFold:
    """Results from a single leave-one-site-out fold."""

    held_out_site: str
    y_true: np.ndarray
    y_pred: np.ndarray
    y_proba: np.ndarray  # (n_test, n_classes) — calibrated probabilities
    classes_in_train: list[int]
    classes_in_test: list[int]
    balanced_accuracy: float
    macro_f1: float


@dataclass
class LOSOResult:
    """Aggregated results across all LOSO folds."""

    folds: list[LOSOFold]
    class_names: tuple[str, ...]

    # Pooled predictions across all folds (concatenated in fold order)
    y_true_all: np.ndarray = field(init=False)
    y_pred_all: np.ndarray = field(init=False)
    y_proba_all: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        self.y_true_all = np.concatenate([f.y_true for f in self.folds])
        self.y_pred_all = np.concatenate([f.y_pred for f in self.folds])
        self.y_proba_all = np.concatenate([f.y_proba for f in self.folds])

    @property
    def balanced_accuracy(self) -> float:
        return balanced_accuracy_score(self.y_true_all, self.y_pred_all)

    @property
    def macro_f1(self) -> float:
        return float(f1_score(self.y_true_all, self.y_pred_all, average="macro",
                              zero_division=0))  # pyright: ignore[reportArgumentType]

    @property
    def confusion_matrix(self) -> np.ndarray:
        return confusion_matrix(
            self.y_true_all, self.y_pred_all, labels=range(len(self.class_names))
        )

    def per_fold_summary(self) -> pd.DataFrame:
        """Per-fold balanced accuracy and macro F1."""
        rows = []
        for f in self.folds:
            rows.append(
                {
                    "held_out": f.held_out_site,
                    "n_test": len(f.y_true),
                    "classes_train": f.classes_in_train,
                    "classes_test": f.classes_in_test,
                    "balanced_acc": round(f.balanced_accuracy, 3),
                    "macro_f1": round(f.macro_f1, 3),
                }
            )
        return pd.DataFrame(rows)

    def classification_report(self) -> str:
        return classification_report(  # pyright: ignore[reportReturnType]
            self.y_true_all, self.y_pred_all, target_names=self.class_names, zero_division=0  # pyright: ignore[reportArgumentType]
        )

    def print_summary(self) -> None:
        print(f"  Balanced accuracy : {self.balanced_accuracy:.3f}")
        print(f"  Macro F1          : {self.macro_f1:.3f}")
        print()
        print(self.per_fold_summary().to_string(index=False))
        print()
        print(self.classification_report())


def run_loso_cv(
    estimator,  # sklearn-compatible estimator (must have predict_proba)
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    class_names: tuple[str, ...],
) -> LOSOResult:
    """Run leave-one-site-out CV and return a LOSOResult.

    Parameters
    ----------
    estimator:
        Unfitted sklearn estimator with a ``predict_proba`` method.
    X, y, groups:
        Feature matrix, ordinal labels, site group labels.
    class_names:
        Tuple of class names in label-code order.
    """
    unique_groups = np.unique(groups)
    n_splits = len(unique_groups)
    gkf = GroupKFold(n_splits=n_splits)

    folds: list[LOSOFold] = []
    for train_idx, test_idx in gkf.split(X, y, groups):
        X_tr, y_tr = X[train_idx], y[train_idx]
        X_te, y_te = X[test_idx], y[test_idx]
        site_held = groups[test_idx][0]

        est = _clone(estimator)
        est.fit(X_tr, y_tr)

        y_pred = est.predict(X_te)
        y_proba = est.predict_proba(X_te)

        # Expand proba to full n_classes columns if the estimator only saw a
        # subset of classes in this training fold (class-absence issue).
        y_proba = _expand_proba(y_proba, est.classes_, len(class_names))

        folds.append(
            LOSOFold(
                held_out_site=site_held,
                y_true=y_te,
                y_pred=y_pred,
                y_proba=y_proba,
                classes_in_train=sorted(set(y_tr.tolist())),
                classes_in_test=sorted(set(y_te.tolist())),
                balanced_accuracy=balanced_accuracy_score(y_te, y_pred),
                macro_f1=f1_score(y_te, y_pred, average="macro", zero_division=0),  # pyright: ignore[reportArgumentType]
            )
        )

    return LOSOResult(folds=folds, class_names=class_names)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _clone(estimator: Any) -> Any:
    """Sklearn clone — deferred import to keep this module TF-free."""
    from sklearn.base import clone

    return clone(estimator)


def _expand_proba(proba: np.ndarray, seen_classes: np.ndarray, n_total: int) -> np.ndarray:
    """Expand a (n, k_seen) proba array to (n, n_total) filling unseen classes with 0."""
    if proba.shape[1] == n_total:
        return proba
    full = np.zeros((len(proba), n_total), dtype=np.float32)
    for j, cls in enumerate(seen_classes):
        full[:, cls] = proba[:, j]
    # Re-normalise rows so they sum to 1 again
    row_sums = full.sum(axis=1, keepdims=True)
    row_sums[row_sums == 0] = 1.0
    return full / row_sums
