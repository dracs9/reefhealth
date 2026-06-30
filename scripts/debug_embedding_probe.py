"""Test the CORRECT SurfPerch workflow: linear probe on 1280-d embeddings.

Hypothesis: the reef_label head is a weak auxiliary output (top-1 ~random on
ReefSet), but the 1280-d EMBEDDINGS are discriminative. A simple logistic-
regression probe on embeddings should classify ReefSet sound classes well.

If this scores high, the fix is to replace the hand-built logit→fish-call
mapping with an embedding probe trained on ReefSet.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, top_k_accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from reefhealth.datasets.reefset import index_clips, balanced_sample
from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.preprocessing.audio import load_clip


def main():
    m = index_clips()
    # Decent per-class sample for a real probe; include ambient as its own class
    sample = balanced_sample(m, per_class=60, ambient_n=60,
                             include_ambient=True, seed=1337)
    print(f"Sample: {len(sample)} clips, {sample['sound_class'].nunique()} classes")

    backbone = SurfPerchBackbone(batch_size=32)

    print("Loading + embedding clips …")
    wfs = [load_clip(p) for p in sample["path"]]
    embeddings, _ = backbone.embed_segments_batched(wfs)   # (N, 1280)
    y = sample["sound_class"].values
    print(f"Embeddings: {embeddings.shape}")

    # Stratified split
    Xtr, Xte, ytr, yte = train_test_split(
        embeddings, y, test_size=0.3, stratify=y, random_state=1337
    )

    # Linear probe
    clf = LogisticRegression(max_iter=2000, C=1.0, class_weight="balanced")
    scaler = StandardScaler().fit(Xtr)
    clf.fit(scaler.transform(Xtr), ytr)

    proba = clf.predict_proba(scaler.transform(Xte))
    pred = clf.predict(scaler.transform(Xte))

    ba = balanced_accuracy_score(yte, pred)
    classes = clf.classes_
    top3 = top_k_accuracy_score(yte, proba, k=3, labels=classes)
    top5 = top_k_accuracy_score(yte, proba, k=5, labels=classes)

    print(f"\n{'='*55}")
    print("EMBEDDING LINEAR PROBE on ReefSet (held-out 30%)")
    print(f"{'='*55}")
    print(f"  classes        : {len(classes)}")
    print(f"  balanced acc   : {ba:.3f}")
    print(f"  top-3 accuracy : {top3:.3f}")
    print(f"  top-5 accuracy : {top5:.3f}")
    print(f"  random baseline: {1/len(classes):.3f}")
    print(f"{'='*55}")
    if ba > 0.5:
        print("✓ Embeddings ARE discriminative — pivot fish-call detection to an")
        print("  embedding probe trained on ReefSet (replaces the logit mapping).")
    else:
        print("✗ Even embeddings score low — deeper input/model issue remains.")


if __name__ == "__main__":
    main()
