"""Train the ReefSet embedding probe — the real SurfPerch sound-event detector.

Pipeline:
  1. Sample balanced clips per class (+ ambient)
  2. Extract 1280-d SurfPerch embeddings (cached to npz — slow part)
  3. Train a calibrated classifier on embeddings, held-out eval
  4. Save ReefSetProbe → artifacts/checkpoints/reefset_embedding_probe.pkl
  5. Plots: per-class accuracy, confusion matrix, Lamont-group separation

Usage
-----
    python scripts/train_reefset_probe.py --per-class 150
    python scripts/train_reefset_probe.py --per-class 60 --quick     # faster
    python scripts/train_reefset_probe.py --reuse-cache               # skip embedding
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
from sklearn.metrics import (balanced_accuracy_score, classification_report,
                             confusion_matrix, top_k_accuracy_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from reefhealth.datasets.reefset import index_clips, balanced_sample
from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.models.reefset_probe import ReefSetProbe, DEFAULT_PROBE_PATH
from reefhealth.preprocessing.audio import load_clip
from reefhealth.paths import EMBEDDINGS_DIR, FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("train_probe")
FIG_DIR = FIGURES_DIR / "reefset_probe"
CACHE = EMBEDDINGS_DIR / "reefset_probe_embeddings.npz"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--per-class", type=int, default=150)
    p.add_argument("--ambient-n", type=int, default=150)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--test-size", type=float, default=0.25)
    p.add_argument("--quick", action="store_true", help="60/class for a fast run.")
    p.add_argument("--reuse-cache", action="store_true",
                   help="Reuse cached embeddings (skip the SurfPerch forward pass).")
    p.add_argument("--out", default=str(DEFAULT_PROBE_PATH))
    return p.parse_args()


# ---------------------------------------------------------------------------
def extract_embeddings(per_class: int, ambient_n: int, batch_size: int):
    """Sample clips, embed them, return (embeddings, labels)."""
    m = index_clips()
    sample = balanced_sample(m, per_class=per_class, ambient_n=ambient_n,
                             include_ambient=True, seed=1337)
    log.info("Sampled %d clips across %d classes",
             len(sample), sample["sound_class"].nunique())

    backbone = SurfPerchBackbone(batch_size=batch_size)
    log.info("Loading + embedding %d clips (this is the slow part)…", len(sample))

    wfs, labels = [], []
    for i, (_, row) in enumerate(sample.iterrows()):
        try:
            wfs.append(load_clip(row["path"]))  # pyright: ignore[reportArgumentType]
            labels.append(row["sound_class"])
        except Exception as exc:
            log.warning("skip %s: %s", row["path"], exc)
        if (i + 1) % 1000 == 0:
            log.info("  loaded %d/%d", i + 1, len(sample))

    embeddings, _ = backbone.embed_segments_batched(wfs)
    labels = np.array(labels)
    np.savez_compressed(CACHE, embeddings=embeddings, labels=labels)
    log.info("Cached embeddings → %s  %s", CACHE, embeddings.shape)
    return embeddings, labels


# ---------------------------------------------------------------------------
def plot_confusion(yte, pred, classes) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    cm = confusion_matrix(yte, pred, labels=classes, normalize="true")
    fig, ax = plt.subplots(figsize=(13, 11))
    sns.heatmap(cm, xticklabels=classes, yticklabels=classes, cmap="viridis",
                vmin=0, vmax=1, square=True, cbar_kws={"shrink": 0.6}, ax=ax)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title("ReefSet embedding probe — row-normalised confusion matrix", fontsize=11)
    ax.tick_params(labelsize=6)
    fig.tight_layout()
    path = FIG_DIR / "confusion_matrix.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_per_class(yte, pred, classes) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    rep = classification_report(yte, pred, labels=classes, output_dict=True,
                                zero_division=0)  # pyright: ignore[reportArgumentType]
    rows = [{"class": c, "recall": rep[c]["recall"], "support": rep[c]["support"]}  # pyright: ignore[reportArgumentType]
            for c in classes if c in rep]
    df = pd.DataFrame(rows).sort_values("recall")
    fig, ax = plt.subplots(figsize=(9, max(6, 0.28 * len(df))))
    colors = ["#d62728" if v < 0.5 else "#ff7f0e" if v < 0.8 else "#2ca02c"
              for v in df["recall"]]
    ax.barh(df["class"], df["recall"], color=colors)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Recall (held-out)")
    ax.set_title("ReefSet probe per-class recall\n(green ≥0.8, orange 0.5–0.8, red <0.5)",
                 fontsize=10)
    for i, (v, s) in enumerate(zip(df["recall"], df["support"])):
        ax.text(v + 0.01, i, f"{v:.2f} (n={int(s)})", va="center", fontsize=7)
    fig.tight_layout()
    path = FIG_DIR / "per_class_recall.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    seed_everything(1337)
    ensure_output_dirs()
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    per_class = 60 if args.quick else args.per_class

    # ---- Embeddings (cached) -------------------------------------------
    if args.reuse_cache and CACHE.exists():
        data = np.load(CACHE, allow_pickle=True)
        embeddings, labels = data["embeddings"], data["labels"]
        log.info("Reused cached embeddings %s", embeddings.shape)
    else:
        embeddings, labels = extract_embeddings(per_class, args.ambient_n, args.batch_size)

    # ---- Train / eval split --------------------------------------------
    Xtr, Xte, ytr, yte = train_test_split(
        embeddings, labels, test_size=args.test_size, stratify=labels,
        random_state=1337,
    )

    # ---- Fit calibrated probe ------------------------------------------
    log.info("Fitting calibrated logistic-regression probe …")
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(
            LogisticRegression(max_iter=3000, C=1.0, class_weight="balanced"),
            method="isotonic", cv=3,
        )),
    ])
    pipeline.fit(Xtr, ytr)
    classes = list(pipeline.classes_)

    # ---- Evaluate -------------------------------------------------------
    proba = pipeline.predict_proba(Xte)
    pred = pipeline.predict(Xte)
    ba = balanced_accuracy_score(yte, pred)
    top3 = top_k_accuracy_score(yte, proba, k=3, labels=classes)
    top5 = top_k_accuracy_score(yte, proba, k=5, labels=classes)

    print(f"\n{'='*60}")
    print("REEFSET EMBEDDING PROBE — held-out evaluation")
    print(f"{'='*60}")
    print(f"  n_train={len(Xtr)}  n_test={len(Xte)}  classes={len(classes)}")
    print(f"  balanced accuracy : {ba:.3f}")
    print(f"  top-3 accuracy    : {top3:.3f}")
    print(f"  top-5 accuracy    : {top5:.3f}")
    print(f"  random baseline   : {1/len(classes):.3f}")
    print(f"{'='*60}")

    plot_confusion(yte, pred, classes)
    plot_per_class(yte, pred, classes)

    # ---- Refit on ALL data + save --------------------------------------
    log.info("Refitting on full dataset for deployment …")
    pipeline.fit(embeddings, labels)
    probe = ReefSetProbe(
        pipeline=pipeline,
        classes=list(pipeline.classes_),
        metadata={
            "balanced_accuracy": round(float(ba), 3),
            "top3": round(float(top3), 3),
            "top5": round(float(top5), 3),
            "n_per_class": per_class,
            "n_total": int(len(labels)),
            "n_classes": len(classes),
        },
    )
    out = Path(args.out)
    probe.save(out)
    print(f"\nProbe saved → {out}")
    print(f"Metadata: {probe.metadata}")


if __name__ == "__main__":
    main()
