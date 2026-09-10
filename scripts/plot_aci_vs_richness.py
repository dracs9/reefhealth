"""Scatter: acoustic complexity (ACI) vs richness — Lamont et al. 2021.

Per recording (n=91): ACI_HF vs *Phonic richness* — the number of distinct fish
call types heard in a recording (0-7). This is the only richness measure
available per recording, and it is ACOUSTIC richness, not species richness.

True fish species richness exists in the workbook's "Fish surveys" sheet, but
its site codes (B1-B3 / BC1-BC3 / GC1-GC3) do NOT map onto the acoustic sites
(Badi / Bontosua / Salisi), so it can only be joined to ACI at habitat level
(3 points). It is therefore not plotted here.

Usage
-----
    python scripts/plot_aci_vs_richness.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
import pandas as pd
from scipy import stats

from reefhealth.datasets.lamont2021 import HABITAT_ORDER, acoustic_feature_table
from reefhealth.health.eda import HABITAT_COLORS
from reefhealth.paths import REPO_ROOT
from reefhealth.utils import get_logger, seed_everything

log = get_logger("aci_vs_richness")
OUT_DIR = REPO_ROOT / "assets" / "docs"
STEM = "aci_vs_phonic_richness"


# ---------------------------------------------------------------------------
def plot(df_ac: pd.DataFrame, out_dir: Path = OUT_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1337)

    fig, ax = plt.subplots(figsize=(7.5, 5.5))

    x = df_ac["ACI_HF"].to_numpy(dtype=float)
    y = df_ac["Phonic richness"].to_numpy(dtype=float)
    jitter = y + rng.uniform(-0.15, 0.15, size=len(y))
    colors = [HABITAT_COLORS.get(h, "gray") for h in df_ac["Habitat type"]]
    ax.scatter(x, jitter, c=colors, s=45, alpha=0.8,
               edgecolors="black", linewidths=0.4, zorder=3)

    slope, intercept = np.polyfit(x, y, 1)
    xs = np.linspace(x.min(), x.max(), 100)
    ax.plot(xs, slope * xs + intercept, color="black", lw=1.4, ls="--", zorder=4)

    rho, p = stats.spearmanr(x, y)
    ax.set_xlabel("Acoustic Complexity Index, high band (ACI_HF, 2-16 kHz)", fontsize=9)
    ax.set_ylabel("Phonic richness (acoustic call types, 0-7; jittered)", fontsize=9)
    ax.set_title("Acoustic complexity vs phonic richness\n"
                 f"Lamont et al. 2021 (Sulawesi reefs) - n={len(x)} recordings, "
                 f"Spearman rho={rho:.2f}, p={p:.3g}", fontsize=11)
    ax.grid(alpha=0.2, zorder=0)

    handles = [Line2D([], [], marker="o", linestyle="none", markersize=8,
                      markerfacecolor=c, markeredgecolor="black",
                      markeredgewidth=0.5, label=h)
               for h, c in HABITAT_COLORS.items()]
    handles.append(Line2D([], [], color="black", lw=1.4, ls="--",
                          label=f"least-squares fit (slope={slope:+.3f})"))
    ax.legend(handles=handles, fontsize=8, loc="upper left")

    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.text(0.5, 0.015,
             "Source: Raw_data_for_Lamont_et_al_2021_soundscape_recovery.xlsx, "
             "sheet 'Acoustic metrics'.\nThe y-axis is acoustic call-type richness, "
             "NOT species richness (no per-recording species count exists).",
             ha="center", fontsize=7, color="#444444")

    png = out_dir / f"{STEM}.png"
    svg = out_dir / f"{STEM}.svg"
    fig.savefig(str(png), dpi=200, bbox_inches="tight")
    fig.savefig(str(svg), bbox_inches="tight")
    plt.close(fig)
    log.info("Saved -> %s", png)
    log.info("Saved -> %s", svg)
    return png


# ---------------------------------------------------------------------------
def main() -> None:
    seed_everything(1337)
    df_ac = acoustic_feature_table()

    print(f"\n{'=' * 68}")
    print("ACI vs PHONIC RICHNESS - Lamont 2021")
    print(f"{'=' * 68}")
    print(f"\nPer recording (n={len(df_ac)}):")
    for band in ("ACI_HF", "ACI_LF"):
        rho, p = stats.spearmanr(df_ac[band], df_ac["Phonic richness"])
        print(f"  {band} vs Phonic richness : Spearman rho={rho:+.3f}  p={p:.4g}")

    print("\nACI_HF by habitat (mean / SD / n):")
    hab = (df_ac.groupby("Habitat type")["ACI_HF"]
                .agg(["mean", "std", "count"]).reindex(HABITAT_ORDER))
    print(hab.round(2).to_string())

    path = plot(df_ac)
    print(f"\nFigure saved -> {path}")
    print(f"             -> {path.with_suffix('.svg')}")


if __name__ == "__main__":
    main()
