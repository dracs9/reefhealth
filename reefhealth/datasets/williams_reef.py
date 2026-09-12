"""Williams et al. reef-acoustics dataset — CNN embeddings + health labels.

Source: Williams et al., "Reef acoustics and AI" (Zenodo 10.5281/zenodo.14841479).
The Indonesian subset is the audio behind the Lamont 2021 restoration study —
same three sites (Badi, Bontosua, Salisi) — but with 3,336 minute-level
recordings and precomputed CNN embeddings, versus the 91 hand-computed index
rows in ``lamont2021``.

Filename convention (encodes the labels):
    <site><reef>.<time><cond>.<recorder>.<date>.NT<time>.wav
    e.g. BoF2.0930D.1678278701.180828.NT0930.wav
         │ │   │  └ condition: H=Healthy, D=Degraded
         │ │   └ time
         │ └ reef-plot id (F2, N11, …)
         └ site: Bo=Bontosua, Sa=Salisi, Ba=Badi

The feature CSVs are stored TRANSPOSED (rows = embedding dims, columns =
recordings), so we transpose on load to get (n_recordings, n_dims).

Evaluation note (critical)
--------------------------
"Healthy" and "degraded" are different physical reef plots, so any split that
separates *places* is confounded. The honest generalisation test is
**leave-one-reef-out** (predict the condition of a reef never heard in training).
Segment-level random CV leaks reef identity and inflates accuracy — that is why
Williams et al. report 0.8-0.96 there. We report both and label them honestly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from reefhealth.paths import DATA_ROOT

WILLIAMS_FEATURES_DIR: Path = (
    DATA_ROOT / "outputs" / "outputs" / "precomputed_features" / "full_dataset_features"
)

SITE_NAMES = {"Bo": "Bontosua", "Sa": "Salisi", "Ba": "Badi"}
CONDITION_NAMES = {"H": "Healthy", "D": "Degraded", "R": "Restored"}

# Feature source → CSV filename stem. "pretrained" = transfer features (honest);
# "trained" = features from the CNN trained on the habitat task (leaky for us);
# "compound" = classic acoustic-index table (different shape, handled separately).
_FEATURE_FILES = {
    "pretrained": "pretrained_CNN_{region}.csv",
    "trained": "trained_CNN_{region}.csv",
}

_NAME_RE = re.compile(r"^([A-Za-z]{2})([A-Za-z]?\d+)\.(\d{3,4})([HDR])\.")


@dataclass
class WilliamsData:
    """Parsed embeddings + metadata for one region/feature-source."""

    X: np.ndarray                 # (N, n_dims) embeddings
    filenames: list[str]          # length N
    site: np.ndarray              # (N,) site name (Bontosua/Salisi/Badi)
    reef: np.ndarray              # (N,) reef-plot id, e.g. "Bontosua/F2"
    condition: np.ndarray         # (N,) Healthy / Degraded
    y: np.ndarray                 # (N,) int: 0=Degraded, 1=Healthy


def _parse_name(name: str) -> tuple[str, str, str] | None:
    """Return (site_name, reef_id, condition_name) or None if unparseable."""
    m = _NAME_RE.match(name)
    if not m:
        return None
    site_code, reef_id, _time, cond_code = m.groups()
    site = SITE_NAMES.get(site_code)
    cond = CONDITION_NAMES.get(cond_code)
    if site is None or cond is None:
        return None
    return site, f"{site}/{reef_id}", cond


def load(region: str = "indo", feature: str = "pretrained") -> WilliamsData:
    """Load embeddings + parsed labels for a region.

    Parameters
    ----------
    region:
        "indo" (has filename labels), "aus", or "poly".
    feature:
        "pretrained" (recommended — honest transfer features) or "trained".
    """
    if feature not in _FEATURE_FILES:
        raise ValueError(f"feature must be one of {list(_FEATURE_FILES)}")
    path = WILLIAMS_FEATURES_DIR / _FEATURE_FILES[feature].format(region=region)
    if not path.exists():
        raise FileNotFoundError(f"Feature file not found: {path}")

    df = pd.read_csv(path)
    # First column is the embedding-dimension index; the rest are recordings.
    dim_col = df.columns[0]
    rec_cols = [c for c in df.columns if c != dim_col]

    # Transpose: (n_dims, n_recordings) → (n_recordings, n_dims)
    X_all = df[rec_cols].to_numpy(dtype=np.float32).T

    filenames, sites, reefs, conds, ys, keep = [], [], [], [], [], []
    for i, name in enumerate(rec_cols):
        parsed = _parse_name(name)
        if parsed is None:
            continue
        site, reef, cond = parsed
        filenames.append(name)
        sites.append(site)
        reefs.append(reef)
        conds.append(cond)
        ys.append(1 if cond == "Healthy" else 0)
        keep.append(i)

    X = X_all[keep]
    return WilliamsData(
        X=X,
        filenames=filenames,
        site=np.array(sites),
        reef=np.array(reefs),
        condition=np.array(conds),
        y=np.array(ys, dtype=np.int64),
    )


def feature_matrix(
    region: str = "indo", feature: str = "pretrained",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (X, y, site_groups, reef_groups) for modelling.

    y: 0=Degraded, 1=Healthy. Use ``reef_groups`` for leave-one-reef-out CV
    (the honest test) and ``site_groups`` for leave-one-site-out.
    """
    d = load(region=region, feature=feature)
    return d.X, d.y, d.site, d.reef
