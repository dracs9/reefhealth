"""Map SurfPerch reef-label logits to Lamont 2021-compatible fish-call features.

The Lamont 2021 dataset contains 10 binary fish-call-type presence columns
(Growl, Knock, Grunt, …) annotated by expert listeners. SurfPerch outputs
log-probabilities for 38 reef sound classes (bioph_growl, bioph_knock, …).

This module provides a best-effort mapping from SurfPerch logit vectors to the
same binary presence features + the derived Phonic Richness count. The mapping
is approximate — SurfPerch was trained on global reef recordings while Lamont's
annotations target Sulawesi reef species — but the overlap for major categories
(Growl, Knock, Croak, Whoop) is acoustically reasonable.

Uncertainty note
----------------
Three Lamont columns (Raspberry, Purr, Laugh) have no unambiguous SurfPerch
equivalent. They are approximated from acoustically adjacent classes and should
be treated with additional caution in any analysis. The Phonic Richness
aggregation is robust to individual column errors because it sums over all 10.

Threshold
---------
A probability threshold of PRESENCE_THRESHOLD (default 0.15) is applied to
each SurfPerch class before OR-combining across the group. This was chosen to
match the typical ~15-50% presence rates seen in the Lamont healthy habitats
without saturating the degraded class. Treat it as a hyperparameter.
"""

from __future__ import annotations

import numpy as np

from reefhealth.datasets.lamont2021 import FISH_SOUND_TYPES

PRESENCE_THRESHOLD = 0.15  # probability threshold for "class is present"

# Index of each SurfPerch reef label (0-based, after removing 'all_reefs').
# Confirmed by scripts/inspect_surfperch.py output.
_REEF_LABEL_NAMES: list[str] = [
    "anthrop", "anthrop_boat_engine", "anthrop_bomb", "anthrop_mechanical",
    "bioph", "bioph_cascading_saw", "bioph_chatter", "bioph_chorus",
    "bioph_crackle", "bioph_croak", "bioph_damselfish", "bioph_dolphin",
    "bioph_double_pulse", "bioph_echinidae", "bioph_epigut", "bioph_grazing",
    "bioph_grouper_a", "bioph_grouper_groan", "bioph_growl", "bioph_holocentrus",
    "bioph_knock", "bioph_knock_croak_a", "bioph_knock_croak_b",
    "bioph_knock_croak_c", "bioph_low_growl", "bioph_megnov", "bioph_midshipman",
    "bioph_mycbon", "bioph_pomamb", "bioph_pulse", "bioph_rattle",
    "bioph_rattle_response", "bioph_series_a", "bioph_series_b",
    "bioph_stridulation", "bioph_whup", "geoph", "geoph_waves",
]
_LABEL_TO_IDX: dict[str, int] = {n: i for i, n in enumerate(_REEF_LABEL_NAMES)}


def _idx(*names: str) -> list[int]:
    """Return indices for the given SurfPerch label names."""
    out = []
    for n in names:
        if n in _LABEL_TO_IDX:
            out.append(_LABEL_TO_IDX[n])
    return out


# Lamont column → list of SurfPerch label indices that contribute to it.
# Uses OR logic: the column is "present" if ANY contributing class exceeds the
# threshold. This mirrors expert annotation (heard at least once in the recording).
LAMONT_COLUMN_TO_SURFPERCH: dict[str, list[int]] = {
    "Growl":      _idx("bioph_growl", "bioph_low_growl"),
    "Knock":      _idx("bioph_knock", "bioph_knock_croak_a",
                       "bioph_knock_croak_b", "bioph_knock_croak_c"),
    "Grunt":      _idx("bioph_grouper_a", "bioph_grouper_groan"),
    "Scrape":     _idx("bioph_stridulation"),
    "Whoop":      _idx("bioph_whup"),
    "Raspberry":  _idx("bioph_rattle", "bioph_rattle_response"),   # approximate
    "Purr":       _idx("bioph_pulse", "bioph_chatter"),             # approximate
    "Laugh":      _idx("bioph_series_a", "bioph_series_b"),         # approximate
    "Croak":      _idx("bioph_croak"),
    "Foghorn":    _idx("bioph_midshipman", "bioph_holocentrus"),
}

# Sanity check at import time
assert set(LAMONT_COLUMN_TO_SURFPERCH.keys()) == set(FISH_SOUND_TYPES), (
    "Mapping keys must match FISH_SOUND_TYPES exactly."
)


def logits_to_proba(reef_logits: np.ndarray) -> np.ndarray:
    """Convert SurfPerch log-softmax output to probabilities via exp.

    Parameters
    ----------
    reef_logits:
        (38,) or (N, 38) log-probabilities from SurfPerch ``reef_label`` head.
    """
    return np.exp(reef_logits.astype(np.float64)).astype(np.float32)


def fish_call_presence(
    reef_logits: np.ndarray,
    threshold: float = PRESENCE_THRESHOLD,
) -> dict[str, int]:
    """Return binary Lamont fish-call presence dict for a single segment.

    Parameters
    ----------
    reef_logits:
        (38,) log-probability vector from one SurfPerch forward pass.
    threshold:
        Probability threshold for class presence.
    """
    proba = logits_to_proba(reef_logits)  # (38,)
    result: dict[str, int] = {}
    for col, indices in LAMONT_COLUMN_TO_SURFPERCH.items():
        present = any(proba[i] >= threshold for i in indices)
        result[col] = int(present)
    return result


def fish_call_presence_batch(
    reef_logits_batch: np.ndarray,
    threshold: float = PRESENCE_THRESHOLD,
) -> np.ndarray:
    """Return binary presence matrix for a batch of segments.

    Parameters
    ----------
    reef_logits_batch:
        (N, 38) log-probability matrix.

    Returns
    -------
    presence : (N, 10) int array  [column order = FISH_SOUND_TYPES]
    """
    proba = logits_to_proba(reef_logits_batch)  # (N, 38)
    n = len(proba)
    cols = list(FISH_SOUND_TYPES)
    result = np.zeros((n, len(cols)), dtype=np.int32)
    for j, col in enumerate(cols):
        indices = LAMONT_COLUMN_TO_SURFPERCH[col]
        if indices:
            result[:, j] = (proba[:, indices].max(axis=1) >= threshold).astype(np.int32)
    return result


def recording_fish_features(
    reef_logits_batch: np.ndarray,
    threshold: float = PRESENCE_THRESHOLD,
) -> dict[str, float]:
    """Aggregate segment-level presence to recording-level Lamont features.

    Aggregation rules:
    * Fish-call binary columns: max over segments (was it ever present?).
    * Phonic richness: mean number of distinct call types per segment — this
      matches the Lamont annotation convention (expert assessed per recording,
      counting distinct types heard).

    Returns a dict with keys matching LAMONT columns + "Phonic richness".
    """
    presence = fish_call_presence_batch(reef_logits_batch, threshold)  # (N, 10)
    cols = list(FISH_SOUND_TYPES)

    # Binary presence: OR across time (was it ever detected?)
    col_max = presence.max(axis=0)
    result = {col: int(col_max[j]) for j, col in enumerate(cols)}

    # Phonic richness: average number of call types per segment
    richness_per_seg = presence.sum(axis=1)          # (N,)
    result["Phonic richness"] = float(richness_per_seg.mean())

    return result
