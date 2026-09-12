"""CoralSoundExplorer (Bora Bora) audio index.

IMPORTANT: the site folders ``naturel`` / ``passe`` / ``touriste`` are
recording *locations*, NOT reef-health labels. Use this dataset for acoustic
feature extraction and unsupervised analysis — never as health ground truth.
See ``reefhealth.datasets.lamont2021`` for validated health labels.

Dataset stats (confirmed 2026-06-30):
  * 1 305 WAV files total (435 per site)
  * 44 100 Hz · mono · 60 s per file
  * Folder convention: YYYY_<site>_<campaign_n>/data_filtree/*.wav
  * Sites: naturel, passe, touriste
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from reefhealth.paths import CSE_AUDIO_ROOT

# Nominal folder-name → display name mapping (NOT health labels)
SITE_DISPLAY: dict[str, str] = {
    "naturel":  "Naturel",
    "passe":    "Passé",
    "touriste": "Touriste",
}


@dataclass
class RecordingEntry:
    """Metadata for a single CSE recording."""

    path: Path
    site: str          # "naturel" | "passe" | "touriste"
    campaign: str      # e.g. "2022_naturel_1"
    year: int
    filename: str


def parse_folder(folder_name: str) -> tuple[str, str, int]:
    """Parse YYYY_<site>_<n> into (site, campaign, year).

    Returns ("unknown", folder_name, 0) on parse failure.
    """
    parts = folder_name.split("_")
    try:
        year = int(parts[0])
        site = parts[1]
        return site, folder_name, year
    except (IndexError, ValueError):
        return "unknown", folder_name, 0


def index_recordings(
    root: Path = CSE_AUDIO_ROOT,
    sites: list[str] | None = None,
) -> pd.DataFrame:
    """Scan the CSE audio root and return a recording manifest.

    Parameters
    ----------
    root:
        Root directory containing the campaign sub-folders.
    sites:
        Optional filter; e.g. ``["naturel", "passe"]``.

    Returns
    -------
    DataFrame with columns: path, site, campaign, year, filename.
    Sorted by site, campaign, filename.
    """
    rows: list[dict] = []
    for wav in sorted(root.rglob("*.wav")):
        try:
            folder = wav.relative_to(root).parts[0]
        except ValueError:
            continue
        site, campaign, year = parse_folder(folder)
        if sites and site not in sites:
            continue
        rows.append({
            "path":     wav,
            "site":     site,
            "campaign": campaign,
            "year":     year,
            "filename": wav.name,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["site", "campaign", "filename"]).reset_index(drop=True)


def recording_manifest(
    root: Path = CSE_AUDIO_ROOT,
    sites: list[str] | None = None,
) -> pd.DataFrame:
    """Alias for ``index_recordings``; name used in the pipeline API."""
    return index_recordings(root=root, sites=sites)
