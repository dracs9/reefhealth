"""Threshold calibration + bootstrap confidence intervals for the health model.

Produces the "defense-grade" numbers: point estimates WITH 95% CIs, plus an
honestly-tuned decision threshold.

Honesty rules
-------------
* Threshold is tuned by cross-validation on the TRAINING site (Bontosua) only,
  then frozen and applied to the held-out sites. We never look at test labels
  to pick it — that would be leakage.
* AUC is reported as the primary metric because it is threshold-independent.
* Bootstrap CIs are computed two ways: resampling segments (optimistic — segments
  within a reef are correlated) and resampling whole reef-plots (honest — reefs
  are the independent deployment unit). We report both.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from typing import Callable

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from reefhealth.datasets.williams_reef import load
from reefhealth.utils import get_logger, seed_everything

log = get_logger("calibrate")
RNG = np.random.default_rng(1337)


def make_model():
    return Pipeline([
        ("s", StandardScaler()),
        ("c", CalibratedClassifierCV(
            LogisticRegression(max_iter=3000, C=1.0, class_weight="balanced"),
            method="isotonic", cv=3)),
    ])


def tune_threshold_on_train(X, y, n_splits=5) -> float:
    """Pick the threshold that maximises balanced accuracy on out-of-fold
    predictions of the TRAINING data. No test labels involved."""
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=1337)
    oof = np.zeros(len(y))
    for tr, va in skf.split(X, y):
        m = make_model()
        m.fit(X[tr], y[tr])
        oof[va] = m.predict_proba(X[va])[:, 1]
    best_t, best_ba = 0.5, 0.0
    for t in np.linspace(0.2, 0.8, 61):
        ba = balanced_accuracy_score(y, (oof >= t).astype(int))
        if ba > best_ba:
            best_ba, best_t = ba, t
    return float(best_t)


def bootstrap_ci(y_true, y_score, thr, groups=None, n_boot=2000):
    """Return dict of (point, lo, hi) for AUC and balanced accuracy.

    If groups is given, resample whole groups (reef-plots); else resample rows.
    """
    y_true = np.asarray(y_true)
    y_score = np.asarray(y_score)
    aucs, bas = [], []
    n = len(y_true)

    # Pick the resampling scheme once, so the group bookkeeping only exists on
    # the branch that uses it (identical draw order to sampling inside the loop).
    draw_idx: Callable[[], np.ndarray]
    if groups is None:
        def draw_rows():
            return RNG.integers(0, n, size=n)

        draw_idx = draw_rows
    else:
        groups = np.asarray(groups)
        uniq = np.unique(groups)
        idx_by_g = {g: np.where(groups == g)[0] for g in uniq}

        def draw_groups():
            picked = RNG.choice(uniq, size=len(uniq), replace=True)
            return np.concatenate([idx_by_g[g] for g in picked])

        draw_idx = draw_groups

    for _ in range(n_boot):
        idx = draw_idx()
        yt, ys = y_true[idx], y_score[idx]
        if len(np.unique(yt)) < 2:
            continue
        aucs.append(roc_auc_score(yt, ys))
        bas.append(balanced_accuracy_score(yt, (ys >= thr).astype(int)))
    def ci(a):
        a = np.array(a)
        return float(np.mean(a)), float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))
    return {"auc": ci(aucs), "bal_acc": ci(bas)}


def main():
    seed_everything(1337)
    d = load("indo", "pretrained")

    tr = d.site == "Bontosua"
    te = d.site != "Bontosua"
    Xtr, ytr = d.X[tr], d.y[tr]
    Xte, yte, reef_te = d.X[te], d.y[te], d.reef[te]

    # --- fit + honest threshold ---
    model = make_model()
    model.fit(Xtr, ytr)
    proba = model.predict_proba(Xte)[:, 1]
    thr_tuned = tune_threshold_on_train(Xtr, ytr)
    log.info("threshold tuned on Bontosua (no test peeking): %.3f", thr_tuned)

    auc_point = roc_auc_score(yte, proba)
    ba_default = balanced_accuracy_score(yte, (proba >= 0.5).astype(int))
    ba_tuned = balanced_accuracy_score(yte, (proba >= thr_tuned).astype(int))

    # --- reef-level aggregation ---
    reefs = np.unique(reef_te)
    reef_true = np.array([yte[reef_te == r][0] for r in reefs])
    reef_score = np.array([proba[reef_te == r].mean() for r in reefs])
    reef_auc = roc_auc_score(reef_true, reef_score)
    reef_ba = balanced_accuracy_score(reef_true, (reef_score >= thr_tuned).astype(int))

    # --- bootstrap CIs ---
    ci_seg = bootstrap_ci(yte, proba, thr_tuned)                       # segment-level
    ci_reefgrp = bootstrap_ci(yte, proba, thr_tuned, groups=reef_te)   # resample reefs
    ci_reeflvl = bootstrap_ci(reef_true, reef_score, thr_tuned, n_boot=2000)

    def fmt(t): return f"{t[0]:.3f} [{t[1]:.3f}–{t[2]:.3f}]"

    print(f"\n{'='*66}")
    print("HEALTH MODEL — defense-grade metrics (train Bontosua → new sites)")
    print(f"{'='*66}")
    print(f"Honest threshold (tuned on train only): {thr_tuned:.3f}\n")

    print("SEGMENT-LEVEL (n=%d), bootstrap over segments:" % len(yte))
    print(f"  AUC          : {fmt(ci_seg['auc'])}   ← threshold-independent, primary")
    print(f"    point estimate : {auc_point:.3f}   (direct, no bootstrap)")
    print(f"  Balanced acc : {fmt(ci_seg['bal_acc'])}   (thr={thr_tuned:.2f})")
    print(f"    default 0.5 thr: {ba_default:.3f}   tuned thr: {ba_tuned:.3f}")

    print("\nSEGMENT-LEVEL, bootstrap over REEF-PLOTS (honest CI, reefs correlated):")
    print(f"  AUC          : {fmt(ci_reefgrp['auc'])}")
    print(f"  Balanced acc : {fmt(ci_reefgrp['bal_acc'])}")

    print("\nREEF-PLOT-LEVEL (n=%d plots, the deployment unit):" % len(reefs))
    print(f"  AUC          : {fmt(ci_reeflvl['auc'])}")
    print(f"  Balanced acc : {fmt(ci_reeflvl['bal_acc'])}")
    print(f"  point: AUC={reef_auc:.3f}  bal_acc={reef_ba:.3f}")

    print(f"\n{'='*66}")
    print("FOR THE SLIDE:")
    print(f"  Cross-site AUC = {ci_seg['auc'][0]:.2f} "
          f"[{ci_seg['auc'][1]:.2f}–{ci_seg['auc'][2]:.2f}]")
    print(f"  Reef-level AUC = {reef_auc:.2f} "
          f"[{ci_reeflvl['auc'][1]:.2f}–{ci_reeflvl['auc'][2]:.2f}]")
    print(f"{'='*66}")


if __name__ == "__main__":
    main()
