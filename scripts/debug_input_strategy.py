"""Find the input preprocessing that makes SurfPerch classify ReefSet correctly.

Tests combinations of:
  - padding: centre-pad-with-silence  vs  tile/repeat-to-fill
  - amplitude: peak-normalised  vs  raw
  - output: softmax  vs  raw-exp
on a balanced sample, reporting top-1 accuracy for each. SurfPerch was trained
on ReefSet, so the correct recipe should yield top-1 >> 0.026 (random).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import librosa
import numpy as np
import soundfile as sf
from scipy.special import softmax

from reefhealth.datasets.reefset import index_clips, balanced_sample
from reefhealth.features.surfperch_features import _LABEL_TO_IDX
from reefhealth.models.backbones.surfperch import SurfPerchBackbone

TARGET_SR = 32_000
TARGET_LEN = 160_000


def _peak(x):
    p = np.max(np.abs(x))
    return x / (p + 1e-8) if p > 1e-8 else x


def load_variant(path, pad="tile", norm="peak"):
    y, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != TARGET_SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=TARGET_SR)
    if norm == "peak":
        y = _peak(y)

    if pad == "centre":
        if len(y) < TARGET_LEN:
            total = TARGET_LEN - len(y)
            y = np.pad(y, (total // 2, total - total // 2))
        else:
            s = (len(y) - TARGET_LEN) // 2
            y = y[s:s + TARGET_LEN]
    elif pad == "tile":
        if len(y) < TARGET_LEN:
            reps = int(np.ceil(TARGET_LEN / len(y)))
            y = np.tile(y, reps)
        y = y[:TARGET_LEN]
    elif pad == "tail":
        if len(y) < TARGET_LEN:
            y = np.pad(y, (0, TARGET_LEN - len(y)))
        else:
            y = y[:TARGET_LEN]
    return y.astype(np.float32)


def main():
    m = index_clips()
    sample = balanced_sample(m, per_class=12, ambient_n=0, include_ambient=False, seed=7)
    true_idx = np.array([_LABEL_TO_IDX.get(c, -1) for c in sample["sound_class"]])
    valid = true_idx >= 0

    backbone = SurfPerchBackbone(batch_size=32)

    strategies = [
        ("centre", "peak"),
        ("tile", "peak"),
        ("tile", "raw"),
        ("tail", "peak"),
    ]

    print(f"Sample: {len(sample)} clips, {valid.sum()} with a SurfPerch head\n")
    print(f"{'pad':8s} {'norm':6s} {'top1_raw':>9s} {'top1_softmax':>13s} {'rowsum_exp':>11s}")
    print("-" * 56)

    for pad, norm in strategies:
        wfs = [load_variant(p, pad=pad, norm=norm) for p in sample["path"]]
        _, logits = backbone.embed_segments_batched(wfs)   # (N,38)

        # argmax is identical for raw logits / exp / softmax, so top1 is the same
        top1 = float((np.argmax(logits, axis=1)[valid] == true_idx[valid]).mean())
        sm = softmax(logits, axis=1)
        rowsum_exp = float(np.exp(logits).sum(axis=1).mean())
        # report top1 from softmax argmax too (sanity: should equal top1)
        top1_sm = float((np.argmax(sm, axis=1)[valid] == true_idx[valid]).mean())
        print(f"{pad:8s} {norm:6s} {top1:9.3f} {top1_sm:13.3f} {rowsum_exp:11.1f}")

    # Detailed top-k for the best-looking strategy (tile/peak)
    print("\nDetail for tile/peak:")
    wfs = [load_variant(p, pad="tile", norm="peak") for p in sample["path"]]
    _, logits = backbone.embed_segments_batched(wfs)
    for k in (1, 3, 5):
        topk = np.argsort(-logits, axis=1)[:, :k]
        acc = float((topk[valid] == true_idx[valid][:, None]).any(axis=1).mean())
        print(f"  top{k}: {acc:.3f}")

    # Is the output maybe SIGMOID multi-label? Check if raw logits in [0,1]-ish
    print(f"\nlogits stats: min={logits.min():.3f} max={logits.max():.3f} "
          f"mean={logits.mean():.3f}")
    print("If logits already in [0,1] → sigmoid multilabel, use as-is (no softmax).")


if __name__ == "__main__":
    main()
