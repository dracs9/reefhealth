"""Loader for the Lamont et al. (2021) reef-soundscape-recovery dataset.

This is the project's *validated reef-health ground truth*: a Sulawesi
restoration study (sites Badi / Bontosua / Salisi) with habitat labels
(Healthy / Degraded / Restored) backed by benthic-cover surveys, fish surveys,
and per-recording acoustic metrics.

Reference
---------
Lamont, T.A.C. et al. (2021). "The sound of recovery: Coral reef restoration
success is detectable in the soundscape." Journal of Applied Ecology.
Data: Dryad.

Important
---------
The workbook contains the *acoustic metrics* and ecological surveys but NOT the
raw audio. It therefore supports (a) defining/validating a health model on
ecoacoustic indices, and (b) calibrating the index -> health mapping that the
audio pipeline targets. It does not support end-to-end audio -> health training.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from reefhealth.paths import LAMONT_XLSX

# Binary (y/n) fish-sound-type presence columns in the "Acoustic metrics" sheet.
FISH_SOUND_TYPES: tuple[str, ...] = (
    "Growl", "Knock", "Grunt", "Scrape", "Whoop",
    "Raspberry", "Purr", "Laugh", "Croak", "Foghorn",
)

# Continuous acoustic-index columns.
ACOUSTIC_INDEX_COLS: tuple[str, ...] = (
    "SPL_LF", "SPL_HF", "ACI_LF", "ACI_HF", "Phonic richness",
)

HABITAT_ORDER: tuple[str, ...] = ("Degraded", "Restored", "Healthy")


@dataclass
class LamontData:
    """Parsed Lamont 2021 tables (only the sheets we currently use)."""

    acoustic_metrics: pd.DataFrame
    benthic_cover: pd.DataFrame
    fish_surveys: pd.DataFrame


def _read_sheet(path: Path, sheet: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet, engine="openpyxl")


def load(path: str | Path = LAMONT_XLSX) -> LamontData:
    """Load the Lamont 2021 workbook into tidy DataFrames."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Lamont workbook not found at {path}. Expected the Dryad raw-data xlsx."
        )
    return LamontData(
        acoustic_metrics=_read_sheet(path, "Acoustic metrics"),
        benthic_cover=_read_sheet(path, "Benthic cover surveys"),
        fish_surveys=_read_sheet(path, "Fish surveys"),
    )


def acoustic_feature_table(path: str | Path = LAMONT_XLSX) -> pd.DataFrame:
    """Return a model-ready table of acoustic features + habitat label.

    Binary fish-sound columns are coerced to {0,1}; an ordinal ``habitat_code``
    (Degraded<Restored<Healthy) is added alongside the categorical label.
    """
    df = load(path).acoustic_metrics.copy()
    df.columns = [str(c).strip() for c in df.columns]

    for col in FISH_SOUND_TYPES:
        if col in df.columns:
            df[col] = (
                df[col].astype(str).str.strip().str.lower().map({"y": 1, "n": 0})
            ).fillna(0).astype(int)

    df["Habitat type"] = df["Habitat type"].astype(str).str.strip()
    code = {name: i for i, name in enumerate(HABITAT_ORDER)}
    df["habitat_code"] = df["Habitat type"].map(code)  # pyright: ignore[reportArgumentType]
    return df


def feature_matrix(path: str | Path = LAMONT_XLSX):
    """Return (X, y, groups, feature_names) for grouped cross-validation.

    X        : float feature matrix (acoustic indices + fish-sound presence)
    y        : ordinal habitat code (0=Degraded, 1=Restored, 2=Healthy)
    groups   : site labels, for site-grouped CV (n is tiny; avoid site leakage)
    """
    df = acoustic_feature_table(path)
    feature_names = [c for c in (*ACOUSTIC_INDEX_COLS, *FISH_SOUND_TYPES) if c in df.columns]
    x = df[feature_names].astype(float).to_numpy()
    y = df["habitat_code"].to_numpy()
    groups = df["Site"].astype(str).to_numpy()
    return x, y, groups, feature_names
