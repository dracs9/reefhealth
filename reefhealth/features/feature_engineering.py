"""Feature engineering transforms on top of raw ecoacoustic indices.

Provides two classes of transforms:

1. **Ratio features** (ACI_HF/ACI_LF, SPL_HF/SPL_LF)
   Scale-invariant spectral-shape descriptors that transfer across recording
   systems without calibration. ACI_HF/ACI_LF > 1 means broadband biophony
   (snapping shrimp, high-freq fish) dominates over low-freq vocalizations.
   These ratios have the same meaning regardless of recording-level gain.

2. **Log-ACI** (log(ACI + 1))
   ACI values follow an approximately log-normal distribution. Log-transforming
   improves the Gaussian assumption of LR/SVM and narrows the dynamic range,
   which helps linear models.

These transforms are applied BEFORE training AND before inference so that both
Lamont training features and CSE inference features go through the same pipeline.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from reefhealth.datasets.lamont2021 import (
    ACOUSTIC_INDEX_COLS,
    FISH_SOUND_TYPES,
)

# Base Lamont features in canonical order
BASE_CONTINUOUS = list(ACOUSTIC_INDEX_COLS)          # ACI_LF, ACI_HF, SPL_LF, SPL_HF, Phonic richness (5)
BASE_BINARY     = list(FISH_SOUND_TYPES)             # 10 fish-call presence columns
BASE_FEATURES   = BASE_CONTINUOUS + BASE_BINARY      # 15 total

# Ratio feature names (added by add_ratio_features)
RATIO_FEATURES  = ["ACI_ratio_HF_LF", "SPL_ratio_HF_LF"]

# Log-ACI feature names (added by log_transform_aci)
LOG_ACI_FEATURES = ["logACI_LF", "logACI_HF"]

# Full extended feature set (use get_feature_names() to select a subset)
ALL_FEATURES = BASE_FEATURES + RATIO_FEATURES + LOG_ACI_FEATURES   # 19 total


def add_ratio_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add ACI_HF/ACI_LF and SPL_HF/SPL_LF ratio columns in-place.

    Ratios are clipped to [0.01, 100] to avoid inf from near-zero denominators.
    """
    df = df.copy()
    eps = 1e-6
    df["ACI_ratio_HF_LF"] = (df["ACI_HF"] / (df["ACI_LF"].abs() + eps)).clip(0.01, 100)
    df["SPL_ratio_HF_LF"] = (df["SPL_HF"] / (df["SPL_LF"].abs() + eps)).clip(0.01, 100)
    return df


def log_transform_aci(df: pd.DataFrame) -> pd.DataFrame:
    """Add log(ACI_LF + 1) and log(ACI_HF + 1) columns."""
    df = df.copy()
    df["logACI_LF"] = np.log1p(df["ACI_LF"].clip(lower=0))
    df["logACI_HF"] = np.log1p(df["ACI_HF"].clip(lower=0))
    return df


def build_feature_df(df: pd.DataFrame, feature_set: str = "full") -> pd.DataFrame:
    """Apply selected transforms and return feature-only DataFrame.

    Parameters
    ----------
    df:
        DataFrame containing at least the BASE_FEATURES columns.
    feature_set:
        One of:
        * ``"base"``    — 15 original Lamont features (no transforms)
        * ``"ratio"``   — 15 base + 2 ratio features (17 total)
        * ``"log"``     — 15 base + 2 log-ACI features (17 total)
        * ``"full"``    — 15 base + 2 ratio + 2 log-ACI (19 total)
        * ``"ratio_only"`` — only ratio + fish-call + phonic richness (13 total)

    Returns
    -------
    DataFrame with only the selected feature columns (no label columns).
    """
    df = df.copy()

    if feature_set in ("ratio", "full"):
        df = add_ratio_features(df)
    if feature_set in ("log", "full"):
        df = log_transform_aci(df)

    if feature_set == "base":
        cols = BASE_FEATURES
    elif feature_set == "ratio":
        cols = BASE_FEATURES + RATIO_FEATURES
    elif feature_set == "log":
        cols = BASE_FEATURES + LOG_ACI_FEATURES
    elif feature_set == "full":
        cols = ALL_FEATURES
    elif feature_set == "ratio_only":
        # Only scale-invariant features — safe for cross-dataset transfer
        cols = RATIO_FEATURES + ["Phonic richness"] + BASE_BINARY
    else:
        raise ValueError(f"Unknown feature_set: {feature_set!r}. "
                         f"Choose from: base, ratio, log, full, ratio_only")

    return df[[c for c in cols if c in df.columns]]  # pyright: ignore[reportReturnType]


def feature_matrix_engineered(
    lamont_path=None,
    feature_set: str = "full",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Load Lamont data, apply feature engineering, return (X, y, groups, names).

    Drop-in replacement for ``reefhealth.datasets.lamont2021.feature_matrix``
    that adds engineered features on top.
    """
    from reefhealth.datasets.lamont2021 import acoustic_feature_table
    from reefhealth.paths import LAMONT_XLSX

    path = lamont_path or LAMONT_XLSX
    df = acoustic_feature_table(path)

    feat_df = build_feature_df(df, feature_set=feature_set)
    feature_names = list(feat_df.columns)

    X = feat_df.values.astype(np.float32)
    y = df["habitat_code"].values.astype(np.int32)
    groups = df["Site"].values

    return X, y, groups, feature_names  # pyright: ignore[reportReturnType]


def inference_feature_dict(
    aci_lf: float,
    aci_hf: float,
    spl_lf: float,
    spl_hf: float,
    phonic_richness: float,
    fish_calls: dict[str, float],
    feature_set: str = "full",
) -> dict[str, float]:
    """Build the feature dict for a single recording at inference time.

    Applies the same transforms as training so features are on the same scale.
    """
    row = {
        "ACI_LF": aci_lf, "ACI_HF": aci_hf,
        "SPL_LF": spl_lf, "SPL_HF": spl_hf,
        "Phonic richness": phonic_richness,
        **fish_calls,
    }
    df = pd.DataFrame([row])
    features = build_feature_df(df, feature_set=feature_set).iloc[0].to_dict()
    return {str(name): float(value) for name, value in features.items()}
