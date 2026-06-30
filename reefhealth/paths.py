"""Canonical filesystem locations for the project.

All paths are resolved relative to the repository root so the package works
regardless of the current working directory. Nothing here touches the network
or creates large artifacts; only output directories are created on demand.
"""

from __future__ import annotations

from pathlib import Path

# repo root = two levels up from this file (reefhealth/paths.py -> repo/)
REPO_ROOT: Path = Path(__file__).resolve().parents[1]

# --- raw data --------------------------------------------------------------
DATA_ROOT: Path = REPO_ROOT / "datasets"

# CoralSoundExplorer (Bora Bora) audio: site soundscapes, NOT health labels.
CSE_AUDIO_ROOT: Path = DATA_ROOT / "CoralSoundExplorer" / "audio" / "audio"

# Lamont et al. 2021 (Sulawesi restoration) — validated reef-health ground truth.
LAMONT_XLSX: Path = (
    DATA_ROOT / "dryad" / "Raw_data_for_Lamont_et_al_2021_soundscape_recovery.xlsx"
)
LAMONT_README_XLSX: Path = (
    DATA_ROOT / "dryad" / "README_for_Raw_data_for_Lamont_et_al_2021_soundscape_recovery.xlsx"
)

# ReefSet — metadata only in this repo (no audio yet).
REEFSET_ROOT: Path = REPO_ROOT / "ReefSet_v1.0"
REEFSET_ANNOTATIONS: Path = REEFSET_ROOT / "reefset_annotations.json"
REEFSET_LABELS_CSV: Path = REEFSET_ROOT / "reefset_labels_by_dataset.csv"

# --- models / backbones ----------------------------------------------------
SURFPERCH_SAVEDMODEL: Path = REPO_ROOT / "surfperch-tensorflow2-1-v1"
SURFPERCH_REEF_LABELS: Path = SURFPERCH_SAVEDMODEL / "assets" / "reef_label.csv"

# --- outputs (created on demand) ------------------------------------------
ARTIFACTS_ROOT: Path = REPO_ROOT / "artifacts"
EMBEDDINGS_DIR: Path = ARTIFACTS_ROOT / "embeddings"
CHECKPOINTS_DIR: Path = ARTIFACTS_ROOT / "checkpoints"
LOGS_DIR: Path = ARTIFACTS_ROOT / "logs"
FIGURES_DIR: Path = ARTIFACTS_ROOT / "figures"


def ensure_output_dirs() -> None:
    """Create the artifact output directories if they do not exist."""
    for d in (ARTIFACTS_ROOT, EMBEDDINGS_DIR, CHECKPOINTS_DIR, LOGS_DIR, FIGURES_DIR):
        d.mkdir(parents=True, exist_ok=True)
