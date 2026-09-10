"""Validate & calibrate the SurfPerch fish-call detector against ReefSet.

ReefSet clips carry ground-truth sound-class labels in SurfPerch's own taxonomy,
so this harness answers two questions:

1. **Is SurfPerch wired up correctly?**
   Top-1 accuracy: does ``argmax(proba)`` match the clip's true class index?
   SurfPerch was trained on ReefSet, so a correct integration should score high
   (>0.6 top-1, >0.85 top-5). A near-zero score means our label ordering or
   logits→proba conversion is broken — NOT the model.

2. **What presence threshold should the Lamont fish-call mapping use?**
   For each of the 10 Lamont fish-call groups we compute the group probability
   (max over the group's SurfPerch indices) on positive clips (true label in the
   group) vs negative clips (ambient + other groups), then pick the threshold
   that maximises F1. This directly fixes the all-zeros bug in
   ``surfperch_features.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve

from reefhealth.datasets.reefset import AMBIENT_LABEL
from reefhealth.features.surfperch_features import (
    LAMONT_COLUMN_TO_SURFPERCH,
    _LABEL_TO_IDX,
    _REEF_LABEL_NAMES,
    logits_to_proba,
)
from reefhealth.models.backbones.surfperch import SurfPerchBackbone
from reefhealth.preprocessing.audio import load_clip
from reefhealth.utils.logging import get_logger

log = get_logger("reefset_val")


# ---------------------------------------------------------------------------
# Inference over a manifest
# ---------------------------------------------------------------------------
@dataclass
class SurfPerchPredictions:
    """SurfPerch outputs over a ReefSet sample."""

    proba: np.ndarray              # (N, 38) probabilities
    true_class: list[str]          # length N — ReefSet ground-truth label
    true_idx: np.ndarray           # (N,) SurfPerch class index, or -1 if no head
    regions: list[str]             # length N
    paths: list[str]               # length N


def run_surfperch(
    manifest: pd.DataFrame,
    backbone: SurfPerchBackbone | None = None,
    batch_size: int = 32,
    verbose: bool = True,
) -> SurfPerchPredictions:
    """Run SurfPerch on every clip in ``manifest`` and return predictions.

    Clips are loaded with ``load_clip`` (centre-padded 1.88 s → 5 s @ 32 kHz).
    """
    backbone = backbone or SurfPerchBackbone(batch_size=batch_size)

    waveforms: list[np.ndarray] = []
    true_class: list[str] = []
    regions: list[str] = []
    paths: list[str] = []

    n = len(manifest)
    for i, (_, row) in enumerate(manifest.iterrows()):
        try:
            wf = load_clip(row["path"])  # pyright: ignore[reportArgumentType]
        except Exception as exc:
            if verbose:
                log.warning("skip %s: %s", row["path"], exc)
            continue
        waveforms.append(wf)
        true_class.append(row["sound_class"])  # pyright: ignore[reportArgumentType]
        regions.append(row.get("region", ""))  # pyright: ignore[reportArgumentType]
        paths.append(str(row["path"]))
        if verbose and (i + 1) % 500 == 0:
            log.info("loaded %d/%d clips", i + 1, n)

    if not waveforms:
        raise RuntimeError("No clips loaded.")

    log.info("Running SurfPerch on %d clips …", len(waveforms))
    _, reef_logits = backbone.embed_segments_batched(waveforms)
    proba = logits_to_proba(reef_logits)            # (N, 38)

    true_idx = np.array(
        [_LABEL_TO_IDX.get(c, -1) for c in true_class], dtype=np.int64
    )

    return SurfPerchPredictions(
        proba=proba, true_class=true_class, true_idx=true_idx,
        regions=regions, paths=paths,
    )


# ---------------------------------------------------------------------------
# Top-k accuracy (integration sanity check)
# ---------------------------------------------------------------------------
def topk_accuracy(pred: SurfPerchPredictions, k: int = 1) -> float:
    """Top-k accuracy over clips whose true class HAS a SurfPerch head.

    ``ambient`` and any class without a reef_label head are excluded (true_idx<0).
    """
    valid = pred.true_idx >= 0
    if valid.sum() == 0:
        return float("nan")
    proba = pred.proba[valid]
    true = pred.true_idx[valid]
    topk = np.argsort(-proba, axis=1)[:, :k]            # (M, k)
    hits = (topk == true[:, None]).any(axis=1)
    return float(hits.mean())


def per_class_topk(pred: SurfPerchPredictions, k: int = 1) -> pd.DataFrame:
    """Per-class top-k accuracy + support, sorted by accuracy ascending."""
    rows = []
    valid = pred.true_idx >= 0
    proba = pred.proba
    for cls in sorted(set(np.array(pred.true_class)[valid])):
        mask = np.array([c == cls for c in pred.true_class]) & valid
        if mask.sum() == 0:
            continue
        idx = _LABEL_TO_IDX[cls]
        topk = np.argsort(-proba[mask], axis=1)[:, :k]
        acc = float((topk == idx).any(axis=1).mean())
        rows.append({"sound_class": cls, f"top{k}_acc": round(acc, 3),
                     "support": int(mask.sum())})
    return pd.DataFrame(rows).sort_values(f"top{k}_acc").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Threshold calibration for the 10 Lamont fish-call groups
# ---------------------------------------------------------------------------
@dataclass
class GroupCalibration:
    group: str                    # Lamont column, e.g. "Knock"
    best_threshold: float
    best_f1: float
    n_positive: int
    n_negative: int
    pos_proba_mean: float
    neg_proba_mean: float


def _group_proba(proba: np.ndarray, group: str) -> np.ndarray:
    """Max probability over the SurfPerch indices that map to a Lamont group."""
    indices = LAMONT_COLUMN_TO_SURFPERCH[group]
    if not indices:
        return np.zeros(len(proba))
    return proba[:, indices].max(axis=1)


# Which ReefSet sound_classes count as POSITIVE for each Lamont group.
# A clip is positive for "Knock" if its true class is any SurfPerch label that
# maps into the Knock group.
def _group_member_labels(group: str) -> set[str]:
    return {_REEF_LABEL_NAMES[i] for i in LAMONT_COLUMN_TO_SURFPERCH[group]}


def calibrate_group_thresholds(
    pred: SurfPerchPredictions,
    use_other_groups_as_negatives: bool = True,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Find the optimal presence threshold per Lamont fish-call group.

    Positives = clips whose true class is in the group.
    Negatives = ambient clips (+ optionally clips from other fish-call groups).

    Returns (report_df, thresholds_dict) where thresholds_dict maps Lamont
    column → best F1 threshold, ready to drop into surfperch_features.py.
    """
    true_class = np.array(pred.true_class)
    calibrations: list[GroupCalibration] = []

    for group in LAMONT_COLUMN_TO_SURFPERCH:
        members = _group_member_labels(group)
        if not members:
            continue

        gproba = _group_proba(pred.proba, group)        # (N,)
        is_pos = np.array([c in members for c in true_class])

        if use_other_groups_as_negatives:
            is_neg = ~is_pos                              # everything else, incl. ambient
        else:
            is_neg = true_class == AMBIENT_LABEL

        pos_mask = is_pos
        neg_mask = is_neg
        if pos_mask.sum() == 0 or neg_mask.sum() == 0:
            continue

        # Build binary labels + scores over pos+neg clips
        eval_mask = pos_mask | neg_mask
        y_true = pos_mask[eval_mask].astype(int)
        y_score = gproba[eval_mask]

        # Sweep thresholds from the PR curve, pick best F1
        prec, rec, thr = precision_recall_curve(y_true, y_score)
        # precision_recall_curve returns len(thr) = len(prec)-1
        f1s = np.divide(2 * prec * rec, prec + rec,
                        out=np.zeros_like(prec), where=(prec + rec) > 0)
        best_i = int(np.argmax(f1s[:-1])) if len(thr) else 0
        best_thr = float(thr[best_i]) if len(thr) else 0.5
        best_f1 = float(f1s[best_i])

        calibrations.append(GroupCalibration(
            group=group,
            best_threshold=round(best_thr, 4),
            best_f1=round(best_f1, 3),
            n_positive=int(pos_mask.sum()),
            n_negative=int(neg_mask.sum()),
            pos_proba_mean=round(float(gproba[pos_mask].mean()), 4),
            neg_proba_mean=round(float(gproba[neg_mask].mean()), 4),
        ))

    report = pd.DataFrame([c.__dict__ for c in calibrations])
    thresholds = {c.group: c.best_threshold for c in calibrations}
    return report, thresholds


def summarize(pred: SurfPerchPredictions) -> dict:
    """Quick scalar summary for logging."""
    return {
        "n_clips": len(pred.true_class),
        "n_with_head": int((pred.true_idx >= 0).sum()),
        "top1": round(topk_accuracy(pred, 1), 3),
        "top3": round(topk_accuracy(pred, 3), 3),
        "top5": round(topk_accuracy(pred, 5), 3),
    }
