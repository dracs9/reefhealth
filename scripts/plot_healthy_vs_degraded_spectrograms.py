"""Figure 3 — Healthy vs Degraded reef spectrograms (visual comparison).

Two spectrograms side by side from the labelled Indonesian tutorial audio
(``datasets/tutorial_sample_data/sample_data``, 60 s / 48 kHz WAVs, class in the
filename prefix: ``H.`` / ``D.`` / ``R.``).

Honesty constraints baked into this script
------------------------------------------
1. Clips are NOT hand-picked. Every H and D file is scored by ACI_HF over its
   full 60 s, and the *median* file of each class is plotted. Within that file
   the plotted 10 s window is the one closest to the file's own median window.
2. The audio is read raw with ``soundfile`` — NOT through
   ``reefhealth.preprocessing.audio.load_segments`` / ``load_clip``, which
   peak-normalise every chunk and would erase the level difference this figure
   exists to show.
3. Both panels share ONE dB colour scale (vmin/vmax from the two spectrograms
   combined). Per-panel autoscaling would manufacture a visual difference even
   from identical audio.
4. SPL values are relative dBFS (see ecoacoustic_indices docstring), not
   calibrated sound-pressure levels.

Usage
-----
    python scripts/plot_healthy_vs_degraded_spectrograms.py
    python scripts/plot_healthy_vs_degraded_spectrograms.py --limit 12   # fast dry run
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
from scipy import signal as scipy_signal
from scipy import stats

from reefhealth.features.ecoacoustic_indices import (acoustic_complexity_index,
                                                     compute_lamont_indices)
from reefhealth.health.eda import HABITAT_COLORS
from reefhealth.paths import REPO_ROOT
from reefhealth.utils import get_logger, seed_everything

log = get_logger("hd_spectrograms")

AUDIO_DIR = REPO_ROOT / "datasets" / "tutorial_sample_data" / "sample_data"
OUT_DIR = REPO_ROOT / "assets" / "docs"
STEM = "healthy_vs_degraded_spectrograms"

CLASSES = {"Healthy": "H", "Degraded": "D"}
HF_BAND = (2_000.0, 16_000.0)   # snapping-shrimp / fish transient band
LF_BAND = (100.0, 2_000.0)      # fish-chorus band
WINDOW_S = 10.0
FMAX_PLOT_KHZ = 16.0


@dataclass
class Pick:
    """The representative clip chosen for one class."""

    label: str
    path: Path
    excerpt: np.ndarray
    sr: int
    offset_s: float
    aci_hf: float           # ACI_HF of the whole 60 s file
    rank: int               # position of this file in the class ACI ranking
    n_files: int
    indices: dict           # compute_lamont_indices() on the plotted excerpt


# ---------------------------------------------------------------------------
def read_raw(path: Path) -> tuple[np.ndarray, int]:
    """Read a WAV as mono float32 WITHOUT normalising (levels must survive)."""
    y, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    return y, int(sr)


def score_class(prefix: str, limit: int | None) -> list[tuple[Path, float]]:
    """ACI_HF over the full recording for every file of one class."""
    paths = sorted(AUDIO_DIR.glob(f"{prefix}.*.wav"))
    if limit is not None:
        paths = paths[:limit]
    if not paths:
        raise FileNotFoundError(f"No '{prefix}.*.wav' files under {AUDIO_DIR}")

    scored = []
    for i, p in enumerate(paths, 1):
        y, sr = read_raw(p)
        aci = acoustic_complexity_index(y, sr, fmin=HF_BAND[0], fmax=HF_BAND[1])
        scored.append((p, aci))
        if i % 25 == 0:
            log.info("  scored %d/%d %s files", i, len(paths), prefix)
    return scored


def pick_median(label: str, scored: list[tuple[Path, float]]) -> Pick:
    """Median-ACI file of the class, and its most typical 10 s window."""
    order = sorted(scored, key=lambda t: t[1])
    mid = len(order) // 2
    path, aci_file = order[mid]

    y, sr = read_raw(path)
    win = int(WINDOW_S * sr)
    n_win = max(1, len(y) // win)
    windows = [y[i * win:(i + 1) * win] for i in range(n_win)]
    scores = np.array([acoustic_complexity_index(w, sr, fmin=HF_BAND[0], fmax=HF_BAND[1])
                       for w in windows])
    # The window closest to this file's own median window = most typical excerpt
    best = int(np.argmin(np.abs(scores - np.median(scores))))

    excerpt = windows[best]
    return Pick(
        label=label,
        path=path,
        excerpt=excerpt,
        sr=sr,
        offset_s=best * WINDOW_S,
        aci_hf=aci_file,
        rank=mid + 1,
        n_files=len(order),
        indices=compute_lamont_indices(excerpt, sr, lf_band=LF_BAND, hf_band=HF_BAND),
    )


def spectrogram_db(x: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """dB magnitude spectrogram, cropped to the plotted band."""
    f, t, S = scipy_signal.spectrogram(x, fs=sr, nperseg=1024, noverlap=768,
                                       mode="magnitude")
    keep = f <= FMAX_PLOT_KHZ * 1000.0
    return f[keep], t, 20.0 * np.log10(S[keep] + 1e-10)


# ---------------------------------------------------------------------------
def plot(picks: list[Pick], out_dir: Path = OUT_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)

    specs = [spectrogram_db(p.excerpt, p.sr) for p in picks]
    # ONE shared dB scale across both panels — otherwise the contrast is an artefact.
    stacked = np.concatenate([S.ravel() for _, _, S in specs])
    vmin, vmax = np.percentile(stacked, [5.0, 99.5])

    fig = plt.figure(figsize=(13.5, 6.6))
    axes = fig.subplots(1, 2, sharey=True)
    # Explicit geometry: the 3-line panel titles, the suptitle and the footer all
    # need reserved space, and tight_layout cannot see fig.text().
    fig.subplots_adjust(left=0.055, right=0.875, top=0.755, bottom=0.20, wspace=0.06)
    mesh = None
    for ax, pick, (f, t, S) in zip(axes, picks, specs):
        # imshow (rasterised) rather than pcolormesh: ~1M cells per panel would
        # make a vector SVG unrenderable.
        mesh = ax.imshow(S, origin="lower", aspect="auto", cmap="magma",
                         vmin=vmin, vmax=vmax, interpolation="nearest",
                         extent=(float(t[0]), float(t[-1]),
                                 float(f[0]) / 1000.0, float(f[-1]) / 1000.0))
        ax.set_ylim(0, FMAX_PLOT_KHZ)
        ax.set_xlabel("Time (s)", fontsize=9)
        ax.axhline(2.0, color="white", lw=0.9, ls="--", alpha=0.7)
        ax.text(0.015, 0.965, "snapping shrimp / transients  2-16 kHz",
                transform=ax.transAxes, fontsize=7, color="white", va="top")
        ax.text(0.015, 0.075, "fish chorus  0.1-2 kHz",
                transform=ax.transAxes, fontsize=7, color="white", va="top")

        idx = pick.indices
        ax.text(0.985, 0.965,
                f"ACI_HF {idx['ACI_HF']:.0f}   ACI_LF {idx['ACI_LF']:.0f}\n"
                f"SPL_HF {idx['SPL_HF']:.1f}   SPL_LF {idx['SPL_LF']:.1f}  dBFS",
                transform=ax.transAxes, fontsize=7, color="white", va="top", ha="right",
                bbox=dict(boxstyle="round,pad=0.35", facecolor="black",
                          edgecolor="white", alpha=0.45, linewidth=0.6))

        color = HABITAT_COLORS.get(pick.label, "black")
        ax.set_title(f"{pick.label} reef\n{pick.path.name}\n"
                     f"median of {pick.n_files} {pick.label.lower()} files "
                     f"(rank {pick.rank}/{pick.n_files}), "
                     f"t = {pick.offset_s:.0f}-{pick.offset_s + WINDOW_S:.0f} s",
                     fontsize=9, color=color)
        for spine in ax.spines.values():
            spine.set_edgecolor(color)
            spine.set_linewidth(1.8)

    axes[0].set_ylabel("Frequency (kHz)", fontsize=9)

    if mesh is None:
        raise RuntimeError("No spectrogram panels were drawn; nothing to scale a colorbar to.")

    cax = fig.add_axes((0.893, 0.20, 0.017, 0.555))
    cbar = fig.colorbar(mesh, cax=cax)
    cbar.set_label("Magnitude (dB rel. full scale) — identical scale on both panels",
                   fontsize=8)
    cbar.ax.tick_params(labelsize=7)

    fig.suptitle("Reef soundscape: Healthy vs Degraded (Indonesia, 48 kHz hydrophone)",
                 fontsize=13, y=0.975)
    fig.text(0.5, 0.015,
             "Source: datasets/tutorial_sample_data/sample_data (60 s WAVs, class in the "
             "filename prefix). Clips are the median-ACI_HF file of each class, not "
             "hand-picked;\nthe excerpt is that file's most typical 10 s window. Audio is "
             "read raw (no per-file peak normalisation) and both panels share one dB "
             "colour scale, so the\ndifference in density and level is a property of the "
             "recordings. SPL is relative dBFS, not calibrated sound pressure.",
             ha="center", fontsize=7, color="#444444")

    png = out_dir / f"{STEM}.png"
    svg = out_dir / f"{STEM}.svg"
    fig.savefig(str(png), dpi=200)
    fig.savefig(str(svg))
    plt.close(fig)
    log.info("Saved -> %s", png)
    log.info("Saved -> %s", svg)
    return png


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None,
                    help="Score only the first N files per class (fast dry run).")
    args = ap.parse_args()

    seed_everything(1337)

    print(f"\n{'=' * 72}")
    print("HEALTHY vs DEGRADED SPECTROGRAMS - tutorial_sample_data")
    print(f"{'=' * 72}")

    scored = {}
    for label, prefix in CLASSES.items():
        log.info("Scoring %s files (ACI_HF over full 60 s) ...", label)
        scored[label] = score_class(prefix, args.limit)

    picks = [pick_median(label, scored[label]) for label in CLASSES]

    print("\nClass-level ACI_HF (whole recording, raw audio):")
    for label in CLASSES:
        vals = np.array([a for _, a in scored[label]])
        print(f"  {label:9s} n={len(vals):3d}  mean={vals.mean():7.1f}  "
              f"median={np.median(vals):7.1f}  min={vals.min():7.1f}  max={vals.max():7.1f}")

    h = np.array([a for _, a in scored["Healthy"]])
    d = np.array([a for _, a in scored["Degraded"]])
    u, p = stats.mannwhitneyu(h, d, alternative="two-sided")
    direction = "Healthy > Degraded" if np.median(h) > np.median(d) else "Degraded > Healthy"
    print(f"\nMann-Whitney U (Healthy vs Degraded ACI_HF): U={u:.1f}  p={p:.4g}  "
          f"[{direction}]")

    print("\nSelected clips:")
    for pk in picks:
        print(f"  {pk.label:9s} {pk.path.name}")
        print(f"            file ACI_HF={pk.aci_hf:.1f} (rank {pk.rank}/{pk.n_files}), "
              f"excerpt t={pk.offset_s:.0f}-{pk.offset_s + WINDOW_S:.0f}s, "
              f"{ {k: round(v, 1) for k, v in pk.indices.items()} }")

    path = plot(picks)
    print(f"\nFigure saved -> {path}")
    print(f"             -> {path.with_suffix('.svg')}")


if __name__ == "__main__":
    main()
