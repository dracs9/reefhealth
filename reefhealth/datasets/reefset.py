"""ReefSet v1.0 — labeled reef sound-event clips (audio IS present in this repo).

ReefSet ships here as 57,074 labeled WAV clips under ``ReefSet_v1.0/dataset/``
plus the count matrix ``reefset_labels_by_dataset.csv``. The clips are ~1.88 s
@ 16 kHz. Filenames encode the label:

    <clip_id>.<region>.<sharer>.<sound_class>.wav
    e.g. 10005.hawaii_himb.conservation_metrics.bioph_knock.wav

The ``sound_class`` field uses SurfPerch's reef_label taxonomy (SurfPerch was
trained on ReefSet), so this dataset is the natural validation/calibration set
for the SurfPerch fish-call detector.

IMPORTANT: these are sound-EVENT labels (knock, growl, boat, …), NOT reef-health
labels. ReefSet validates the detector; health labels come only from Lamont 2021.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from reefhealth.paths import REEFSET_LABELS_CSV, REEFSET_ROOT

REEFSET_AUDIO_DIR: Path = REEFSET_ROOT / "dataset"

# 'ambient' is a ReefSet background class with NO SurfPerch reef_label head —
# it is the natural NEGATIVE control for threshold calibration.
AMBIENT_LABEL = "ambient"


def label_counts(path: Path = REEFSET_LABELS_CSV) -> pd.DataFrame:
    """Load the per-dataset class-count matrix (class label x campaign)."""
    return pd.read_csv(path)


def parse_clip_name(name: str) -> tuple[str, str, str]:
    """Parse '<id>.<region>.<sharer>.<sound_class>.wav' → (clip_id, region, sound_class).

    The sound_class may itself contain dots historically; we take everything
    after the 3rd field as the class (rejoined with '.'), then strip '.wav'.
    Returns ("", "", "") on parse failure.
    """
    stem = name[:-4] if name.lower().endswith(".wav") else name
    parts = stem.split(".")
    if len(parts) < 4:
        return "", "", ""
    clip_id = parts[0]
    region = parts[1]
    sound_class = ".".join(parts[3:])
    return clip_id, region, sound_class


def index_clips(
    audio_dir: Path = REEFSET_AUDIO_DIR,
    classes: list[str] | None = None,
) -> pd.DataFrame:
    """Scan the ReefSet audio dir and return a manifest DataFrame.

    Parameters
    ----------
    audio_dir:
        Directory containing the *.wav clips.
    classes:
        Optional filter; only keep clips whose sound_class is in this list.

    Returns
    -------
    DataFrame columns: path, clip_id, region, sound_class.
    """
    rows: list[dict] = []
    for wav in audio_dir.glob("*.wav"):
        clip_id, region, sound_class = parse_clip_name(wav.name)
        if not sound_class:
            continue
        if classes and sound_class not in classes:
            continue
        rows.append({
            "path": wav,
            "clip_id": clip_id,
            "region": region,
            "sound_class": sound_class,
        })
    return pd.DataFrame(rows)


def balanced_sample(
    manifest: pd.DataFrame,
    per_class: int = 100,
    classes: list[str] | None = None,
    seed: int = 1337,
    include_ambient: bool = True,
    ambient_n: int | None = None,
) -> pd.DataFrame:
    """Sample up to ``per_class`` clips from each sound class.

    Parameters
    ----------
    manifest:
        Output of ``index_clips``.
    per_class:
        Max clips to draw per class (classes with fewer get all of them).
    classes:
        Restrict to these classes (plus ambient if include_ambient). None = all.
    include_ambient:
        Always include ambient clips as a negative control.
    ambient_n:
        How many ambient clips to draw (default: per_class). Use a larger value
        for robust threshold calibration.

    Returns
    -------
    Shuffled sampled manifest with the same columns.
    """
    rng = np.random.default_rng(seed)
    keep_classes = set(classes) if classes else set(manifest["sound_class"].unique())
    if include_ambient:
        keep_classes.add(AMBIENT_LABEL)

    parts: list[pd.DataFrame] = []
    for cls, grp in manifest.groupby("sound_class"):
        if cls not in keep_classes:
            continue
        n = ambient_n if (cls == AMBIENT_LABEL and ambient_n) else per_class
        n = min(n, len(grp))
        idx = rng.choice(len(grp), size=n, replace=False)
        parts.append(grp.iloc[idx])

    if not parts:
        return manifest.iloc[0:0]

    out = pd.concat(parts, ignore_index=True)
    return out.sample(frac=1.0, random_state=seed).reset_index(drop=True)
