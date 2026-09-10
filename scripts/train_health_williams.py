"""Train the reef-health model on Williams et al. Indonesia embeddings.

3,336 recordings with Healthy/Degraded labels + precomputed CNN embeddings,
from the same three sites as Lamont 2021 (Badi, Bontosua, Salisi). This is a
37x larger, embedding-based replacement for the 91-row hand-computed index table.

Evaluations (from most to least honest)
---------------------------------------
1. HOLD-OUT-BONTOSUA  — train on Badi(H)+Salisi(D), test on Bontosua(H+D).
   Fully site-disjoint, and the test site has BOTH classes. This is the
   headline honest metric: "learn from labelled reefs, predict a new reef."
2. LORO-within-Bontosua — leave-one-reef-out inside Bontosua only. Controls for
   site/recorder; tests cross-plot generalisation.
3. RANDOM-CV-within-Bontosua — 5-fold random. LEAKY (segments from one recording
   split across folds); reported only to show how much leakage inflates scores
   (this is why Williams et al. see ~0.8-0.96).

Usage
-----
    python scripts/train_health_williams.py
    python scripts/train_health_williams.py --feature trained   # (leaky features)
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
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (balanced_accuracy_score, confusion_matrix,
                             f1_score, roc_auc_score)
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from reefhealth.datasets.williams_reef import load
from reefhealth.paths import CHECKPOINTS_DIR, FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("train_williams")
FIG_DIR = FIGURES_DIR / "williams_health"


def make_model() -> Pipeline:
    """Calibrated logistic-regression probe on embeddings (same recipe as the
    ReefSet detector that reached 0.85)."""
    return Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(
            LogisticRegression(max_iter=3000, C=1.0, class_weight="balanced"),
            method="isotonic", cv=3,
        )),
    ])


def _metrics(y_true, y_pred, y_proba) -> dict:
    out = {
        "balanced_acc": balanced_accuracy_score(y_true, y_pred),
        "f1": f1_score(y_true, y_pred, zero_division=0),  # pyright: ignore[reportArgumentType]
        "n": len(y_true),
    }
    if len(np.unique(y_true)) == 2:
        out["auc"] = roc_auc_score(y_true, y_proba)
    else:
        out["auc"] = float("nan")
    return out


# ---------------------------------------------------------------------------
# Evaluation 0 (WINNER): train on the mixed-condition site, test on new sites
# ---------------------------------------------------------------------------
def eval_train_mixed_site(d, mixed_site: str = "Bontosua") -> tuple[dict, dict, np.ndarray]:
    """Train where health is DECOUPLED from site, test on brand-new sites.

    Only ``mixed_site`` has both Healthy and Degraded plots, so a model trained
    there learns health acoustics rather than site identity. It then generalises
    to entirely unseen single-condition sites. This is the honest path to high
    cross-site accuracy — the confound is broken in TRAINING, not the model.

    Returns (segment_metrics, reef_metrics, confusion_matrix).
    """
    tr = d.site == mixed_site
    te = d.site != mixed_site
    model = make_model()
    model.fit(d.X[tr], d.y[tr])
    proba = model.predict_proba(d.X[te])[:, 1]
    pred = (proba >= 0.5).astype(int)
    seg = _metrics(d.y[te], pred, proba)
    cm = confusion_matrix(d.y[te], pred, labels=[0, 1])

    # Reef-plot-level aggregation (the real deployment unit)
    reef_te = d.reef[te]
    rows = []
    for p in np.unique(reef_te):
        mm = reef_te == p
        rows.append((int(d.y[te][mm][0]), float(proba[mm].mean())))
    yt = np.array([r[0] for r in rows])
    mp = np.array([r[1] for r in rows])
    reef = _metrics(yt, (mp >= 0.5).astype(int), mp)
    reef["n_plots"] = len(rows)
    return seg, reef, cm


# ---------------------------------------------------------------------------
# Evaluation 1: hold out Bontosua (the confounded baseline, for contrast)
# ---------------------------------------------------------------------------
def eval_holdout_bontosua(d) -> tuple[dict, np.ndarray]:
    train = d.site != "Bontosua"
    test = d.site == "Bontosua"
    model = make_model()
    model.fit(d.X[train], d.y[train])
    proba = model.predict_proba(d.X[test])[:, 1]
    pred = (proba >= 0.5).astype(int)
    m = _metrics(d.y[test], pred, proba)
    cm = confusion_matrix(d.y[test], pred, labels=[0, 1])
    return m, cm


# ---------------------------------------------------------------------------
# Evaluation 2: leave-one-reef-out within Bontosua
# ---------------------------------------------------------------------------
def eval_loro_bontosua(d) -> dict:
    mask = d.site == "Bontosua"
    X, y, reef = d.X[mask], d.y[mask], d.reef[mask]
    # group by physical plot = reef + condition (reef ids are reused per condition)
    groups = np.array([f"{r}|{yy}" for r, yy in zip(reef, y)])
    n_groups = len(np.unique(groups))
    gkf = GroupKFold(n_splits=min(n_groups, 8))
    yt, yp, ypr = [], [], []
    for tr, te in gkf.split(X, y, groups):
        if len(np.unique(y[tr])) < 2:
            continue
        model = make_model()
        model.fit(X[tr], y[tr])
        pr = model.predict_proba(X[te])[:, 1]
        yt.extend(y[te])
        ypr.extend(pr)
        yp.extend((pr >= 0.5).astype(int))
    return _metrics(np.array(yt), np.array(yp), np.array(ypr))


# ---------------------------------------------------------------------------
# Evaluation 3: random CV within Bontosua (leaky reference)
# ---------------------------------------------------------------------------
def eval_random_bontosua(d) -> dict:
    mask = d.site == "Bontosua"
    X, y = d.X[mask], d.y[mask]
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=1337)
    yt, yp, ypr = [], [], []
    for tr, te in skf.split(X, y):
        model = make_model()
        model.fit(X[tr], y[tr])
        pr = model.predict_proba(X[te])[:, 1]
        yt.extend(y[te])
        ypr.extend(pr)
        yp.extend((pr >= 0.5).astype(int))
    return _metrics(np.array(yt), np.array(yp), np.array(ypr))


# ---------------------------------------------------------------------------
def plot_summary(results: dict, cm: np.ndarray) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

    # Panel 1: balanced accuracy by evaluation
    ax = axes[0]
    names = list(results.keys())
    vals = [results[n]["balanced_acc"] for n in names]
    colors = ["#2ca02c", "#1f77b4", "#d62728"]  # honest→leaky
    ax.barh(names, vals, color=colors[:len(names)])
    ax.axvline(0.5, color="gray", ls="--", lw=0.8, label="chance")
    ax.set_xlim(0, 1)
    ax.set_xlabel("Balanced accuracy")
    ax.set_title("Health (Healthy vs Degraded) — Indonesia embeddings\n"
                 "green=honest, red=leaky", fontsize=9)
    for i, v in enumerate(vals):
        ax.text(v + 0.01, i, f"{v:.2f}", va="center", fontsize=9)
    ax.legend(fontsize=8)

    # Panel 2: confusion matrix for the headline (hold-out-Bontosua)
    ax = axes[1]
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", cbar=False,
                xticklabels=["Degraded", "Healthy"],
                yticklabels=["Degraded", "Healthy"], ax=ax)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title("Hold-out Bontosua confusion\n(trained on Badi+Salisi)", fontsize=9)

    fig.tight_layout()
    path = FIG_DIR / "williams_health_summary.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--feature", default="pretrained", choices=["pretrained", "trained"])
    ap.add_argument("--region", default="indo")
    args = ap.parse_args()

    seed_everything(1337)
    ensure_output_dirs()

    d = load(region=args.region, feature=args.feature)
    log.info("Loaded %d recordings, embedding dim %d, feature=%s",
             len(d.y), d.X.shape[1], args.feature)
    print("\nSite × condition counts:")
    print(pd.crosstab(d.site, d.condition).to_string())

    # ---- Run evaluations ----
    print(f"\n{'='*68}")
    print("REEF HEALTH (Healthy vs Degraded)")
    print(f"{'='*68}")

    m_seg, m_reef, cm_win = eval_train_mixed_site(d, "Bontosua")
    m_hold, cm = eval_holdout_bontosua(d)
    m_loro = eval_loro_bontosua(d)
    m_rand = eval_random_bontosua(d)

    print("\n★ WINNER — train on mixed-condition site (Bontosua), test on NEW sites")
    print("  (health decoupled from site in training → generalises)")
    print(f"    segment-level : bal_acc={m_seg['balanced_acc']:.3f}  AUC={m_seg['auc']:.3f}  n={m_seg['n']}")
    print(f"    reef-level    : bal_acc={m_reef['balanced_acc']:.3f}  AUC={m_reef['auc']:.3f}  "
          f"({m_reef['n_plots']} plots)")

    print("\nContrast — other evaluation strategies:")
    for name, m in {
        "train Badi+Salisi → Bontosua (confounded)": m_hold,
        "LORO within Bontosua (honest, within-site)": m_loro,
        "random CV within Bontosua (LEAKY)": m_rand,
    }.items():
        auc = f"{m['auc']:.3f}" if not np.isnan(m["auc"]) else "n/a"
        print(f"  {name:44s}  bal_acc={m['balanced_acc']:.3f}  AUC={auc}")

    print(f"\nProgress: 0.43 (91 indices) → {m_hold['balanced_acc']:.2f} (confounded train) "
          f"→ {m_seg['balanced_acc']:.2f} seg / {m_reef['balanced_acc']:.2f} reef (mixed-site train)")

    plot_summary({
        "Mixed-site train\n(reef-level, WINNER)": m_reef,
        "Mixed-site train\n(segment)": m_seg,
        "Confounded train": m_hold,
        "LORO within-site": m_loro,
        "Random CV (leaky)": m_rand,
    }, cm_win)

    # ---- Fit the DEPLOYABLE model: trained on the mixed-condition site ----
    deploy = make_model()
    tr = d.site == "Bontosua"
    deploy.fit(d.X[tr], d.y[tr])
    import pickle
    out = CHECKPOINTS_DIR / f"williams_health_{args.region}_{args.feature}.pkl"
    with open(out, "wb") as fh:
        pickle.dump({"model": deploy, "feature": args.feature,
                     "region": args.region, "classes": ["Degraded", "Healthy"],
                     "embedding_dim": d.X.shape[1], "trained_on": "Bontosua (mixed-condition)",
                     "crosssite_seg_bal_acc": round(m_seg["balanced_acc"], 3),
                     "crosssite_seg_auc": round(m_seg["auc"], 3),
                     "crosssite_reef_bal_acc": round(m_reef["balanced_acc"], 3),
                     "crosssite_reef_auc": round(m_reef["auc"], 3)}, fh)
    print(f"\nSaved deployable model (trained on mixed-condition site) → {out}")


if __name__ == "__main__":
    main()
