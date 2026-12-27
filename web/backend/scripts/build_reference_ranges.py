"""Build ``app/ml/reference_ranges.json`` from healthy-labelled recordings.

The report compares each indicator with a "typical healthy-reef range". There
is no published range for these uncalibrated, hydrophone-dependent indicators,
so this script derives one from whatever ``H.*``-labelled recordings
(Williams et al. 2025, Sulawesi) are available, and records how many recordings
and reef plots it rests on. With the default seed pool that is a handful of
files from two plots, so the UI labels it "indicative only".

Only ``H.`` files are used. The label prefix is a health label in this project
(D./R. are degraded/restored); site or folder names are never used as labels.

    .\\.venv\\Scripts\\python.exe web\\backend\\scripts\\build_reference_ranges.py [DIR ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.ml import indicators as ind  # noqa: E402
from reefhealth.preprocessing.audio import load_segments  # noqa: E402

REPO_ROOT = BACKEND.parents[1]
OUT = BACKEND / "app" / "ml" / "reference_ranges.json"


def recording_indicators(path: Path) -> tuple[dict, dict]:
    audio = load_segments(path)
    rows, bands = [], []
    for seg in audio.segments:
        i, b, _ = ind.segment_indicators(seg.waveform_native, seg.native_sr)
        rows.append(i)
        bands.append(b)
    return ind.aggregate(rows), ind.aggregate(bands)


def summarise(values: list[dict]) -> dict:
    out = {}
    for key in values[0]:
        v = np.array([r[key] for r in values if r[key] is not None], dtype=np.float64)
        if v.size:
            out[key] = {"p25": float(np.percentile(v, 25)), "median": float(np.median(v)),
                        "p75": float(np.percentile(v, 75)), "min": float(v.min()),
                        "max": float(v.max()), "n": int(v.size)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="*", type=Path, default=[REPO_ROOT / "datasets" / "seed_pool"])
    args = ap.parse_args()

    files = sorted(p for d in args.dirs for p in d.glob("H.*.wav"))
    if not files:
        sys.exit("No H.*.wav files found — nothing to build a reference from.")
    plots = sorted({p.name.split(".")[1] for p in files})
    per_rec, per_bands = [], []
    for p in files:
        i, b = recording_indicators(p)
        per_rec.append(i)
        per_bands.append(b)
        print(f"  {p.name}")

    data = {
        "label": "Healthy reef plots, Sulawesi (Williams et al. 2025)",
        "note": ("Indicative only: derived from a small number of healthy-labelled recordings "
                 "from one region and one recorder type. Levels are dBFS (uncalibrated) and "
                 "are only comparable with similar equipment and gain."),
        "n_recordings": len(files),
        "n_plots": len(plots),
        "plots": plots,
        "generated": date.today().isoformat(),
        "indicators": summarise(per_rec),
        "bands": summarise(per_bands),
    }
    OUT.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"wrote {OUT} from {len(files)} recordings / {len(plots)} plots")


if __name__ == "__main__":
    main()
