"""Test the reef-health approach on the Williams tutorial audio (labeled raw WAV).

The 262 tutorial clips are raw 48 kHz / 60 s Indonesian recordings with labels
in the filename: <cond>.<site><reef>.<time>... where cond in {H,D,R} and
site in {Bo,Sa,Ba}. This is a genuine end-to-end test:

    raw audio → SurfPerch 1280-d embeddings → health model → H/D/R

It answers two things at once:
  1. Does the "train on the mixed-condition site" principle hold with SurfPerch
     (1280-d reef-tuned) features instead of Williams' 128-d bird-CNN?
  2. Does the full raw-audio pipeline work (not just precomputed embeddings)?

Embeddings are mean-pooled over the 12 five-second segments per 60 s file and
cached, so re-runs are instant.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (balanced_accuracy_score, classification_report,
                             confusion_matrix)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.preprocessing.audio import load_segments
from reefhealth.paths import EMBEDDINGS_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("test_tutorial")

TUT_DIR = ROOT / "datasets" / "tutorial_sample_data" / "sample_data"
CACHE = EMBEDDINGS_DIR / "tutorial_surfperch_embeddings.npz"
SITEMAP = {"Bo": "Bontosua", "Sa": "Salisi", "Ba": "Badi"}
CONDMAP = {"D": "Degraded", "R": "Restored", "H": "Healthy"}
_RE = re.compile(r"([HDR])\.([A-Za-z]{2})([A-Za-z]?\d+)\.")


def parse(name: str):
    m = _RE.match(name)
    if not m:
        return None
    c, s, reef = m.groups()
    return CONDMAP.get(c), SITEMAP.get(s), f"{SITEMAP.get(s)}/{reef}"


def extract_embeddings():
    files = sorted(TUT_DIR.glob("*.wav"))
    backbone = SurfPerchBackbone(batch_size=16)
    X, cond, site, reef = [], [], [], []
    for i, f in enumerate(files):
        p = parse(f.name)
        if p is None:
            continue
        c, s, r = p
        try:
            audio = load_segments(f)
            if not audio.segments:
                continue
            segs = [sg.waveform_32k for sg in audio.segments]
            emb, _ = backbone.embed_segments_batched(segs)
            X.append(emb.mean(axis=0))     # mean-pool over the 60 s file
            cond.append(c); site.append(s); reef.append(r)
        except Exception as e:
            log.warning("skip %s: %s", f.name, e)
        if (i + 1) % 50 == 0:
            log.info("embedded %d/%d", i + 1, len(files))
    X = np.array(X, dtype=np.float32)
    np.savez_compressed(CACHE, X=X, cond=np.array(cond),
                        site=np.array(site), reef=np.array(reef))
    log.info("cached → %s %s", CACHE, X.shape)
    return X, np.array(cond), np.array(site), np.array(reef)


def make_model():
    return Pipeline([
        ("s", StandardScaler()),
        ("c", CalibratedClassifierCV(
            LogisticRegression(max_iter=3000, C=1.0, class_weight="balanced"),
            method="isotonic", cv=3)),
    ])


def main():
    seed_everything(1337)
    ensure_output_dirs()

    if "--reuse-cache" in sys.argv and CACHE.exists():
        d = np.load(CACHE, allow_pickle=True)
        X, cond, site, reef = d["X"], d["cond"], d["site"], d["reef"]
        log.info("reused cache %s", X.shape)
    else:
        X, cond, site, reef = extract_embeddings()

    print(f"\nSurfPerch embeddings: {X.shape}")
    print("Site × condition:")
    print(pd.crosstab(site, cond).to_string())

    classes = ["Degraded", "Restored", "Healthy"]

    # ---- WINNER setup: train on mixed-condition site (Bontosua), test others
    tr = site == "Bontosua"
    te = site != "Bontosua"
    model = make_model()
    model.fit(X[tr], cond[tr])
    pred = model.predict(X[te])

    print(f"\n{'='*62}")
    print("END-TO-END: raw WAV → SurfPerch → health (3-class H/D/R)")
    print("Train on Bontosua (all 3 conditions) → test Badi + Salisi")
    print(f"{'='*62}")
    ba = balanced_accuracy_score(cond[te], pred)
    print(f"  Balanced accuracy (cross-site): {ba:.3f}   (chance = 0.33)")
    print("\nPer-class:")
    print(classification_report(cond[te], pred, labels=classes, zero_division=0))
    print("Confusion (rows=true, cols=pred)  order:", classes)
    print(confusion_matrix(cond[te], pred, labels=classes))

    # ---- Binary H vs D (drop Restored) for direct comparison to 0.79 result
    keep = np.isin(cond, ["Healthy", "Degraded"])
    Xb, cb, sb = X[keep], cond[keep], site[keep]
    trb = sb == "Bontosua"; teb = sb != "Bontosua"
    if trb.sum() and teb.sum() and len(np.unique(cb[trb])) == 2:
        mb = make_model(); mb.fit(Xb[trb], cb[trb])
        bab = balanced_accuracy_score(cb[teb], mb.predict(Xb[teb]))
        print(f"\nBinary H-vs-D (train Bontosua → test Badi+Salisi): bal_acc={bab:.3f}")
        print("  (compare: 0.79 with Williams 128-d embeddings on the full set)")


if __name__ == "__main__":
    main()
