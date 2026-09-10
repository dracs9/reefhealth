"""Graph 2 — reef health vs acoustic complexity (Lamont et al. 2021).

Scatter of ACI_HF (x) against reef health (y) for all 91 recordings.

Health in this dataset is an *ordinal* label (Degraded < Restored < Healthy)
backed by benthic-cover surveys, not a continuous score — so the points are
jittered on y and the association is tested with rank statistics:

  * Spearman rho on the ordinal health code (monotone trend)
  * Kruskal-Wallis H across the three habitats (any difference at all)
  * Mann-Whitney U for each habitat pair

Usage
-----
    python scripts/plot_aci_vs_health.py
    python scripts/plot_aci_vs_health.py --band ACI_LF
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from scipy import stats

from reefhealth.datasets.lamont2021 import HABITAT_ORDER, acoustic_feature_table
from reefhealth.health.eda import HABITAT_COLORS
from reefhealth.paths import REPO_ROOT
from reefhealth.utils import get_logger, seed_everything

log = get_logger("aci_vs_health")
OUT_DIR = REPO_ROOT / "assets" / "docs"
STEM = "reef_health_vs_aci"


# ---------------------------------------------------------------------------
def pairwise_tests(df: pd.DataFrame, band: str) -> pd.DataFrame:
    """Mann-Whitney U for every habitat pair on ``band``."""
    rows = []
    habitats = list(HABITAT_ORDER)
    for i, h1 in enumerate(habitats):
        for h2 in habitats[i + 1:]:
            g1 = df.loc[df["Habitat type"] == h1, band].dropna().to_numpy()
            g2 = df.loc[df["Habitat type"] == h2, band].dropna().to_numpy()
            u, p = stats.mannwhitneyu(g1, g2, alternative="two-sided")
            # scipy stubs type the unpacked result as a bare tuple element.
            rows.append({"pair": f"{h1} vs {h2}", "U": u, "p_value": p,
                         "significant": p < 0.05})  # pyright: ignore[reportOperatorIssue]
    return pd.DataFrame(rows).set_index("pair")


# ---------------------------------------------------------------------------
def plot(df: pd.DataFrame, band: str, out_dir: Path = OUT_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1337)

    fig, ax = plt.subplots(figsize=(8.5, 5.0))

    x = df[band].to_numpy(dtype=float)
    y = df["habitat_code"].to_numpy(dtype=float)
    jitter = y + rng.uniform(-0.18, 0.18, size=len(y))
    colors = [HABITAT_COLORS.get(h, "gray") for h in df["Habitat type"]]
    ax.scatter(x, jitter, c=colors, s=45, alpha=0.8,
               edgecolors="black", linewidths=0.4, zorder=3)

    # Per-habitat mean +/- 1 SD, drawn on the class row
    for code, hab in enumerate(HABITAT_ORDER):
        sub = df.loc[df["Habitat type"] == hab, band].dropna()
        if sub.empty:
            continue
        mu, sd = float(sub.mean()), float(sub.std())
        ax.errorbar(mu, code, xerr=sd, fmt="D", markersize=7,
                    color="black", markerfacecolor=HABITAT_COLORS.get(hab, "gray"),
                    ecolor="black", elinewidth=1.4, capsize=5, zorder=5)
        ax.annotate(f"mean {mu:.1f} +/- {sd:.1f}  (n={len(sub)})",
                    (mu, code), textcoords="offset points", xytext=(0, 14),
                    ha="center", fontsize=7.5, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor="white",
                              edgecolor="none", alpha=0.85))

    # Monotone trend across the ordinal health axis
    slope, intercept = np.polyfit(x, y, 1)
    xs = np.linspace(x.min(), x.max(), 100)
    ax.plot(xs, slope * xs + intercept, color="black", lw=1.4, ls="--", zorder=4)

    rho, p_rho = stats.spearmanr(x, y)
    groups = [df.loc[df["Habitat type"] == h, band].dropna().to_numpy()
              for h in HABITAT_ORDER]
    h_stat, p_kw = stats.kruskal(*[g for g in groups if len(g)])

    ax.set_yticks(range(len(HABITAT_ORDER)))
    ax.set_yticklabels(HABITAT_ORDER)
    ax.set_ylim(-0.6, len(HABITAT_ORDER) - 0.25)
    ax.set_xlabel(f"Acoustic Complexity Index, "
                  f"{'high' if band.endswith('HF') else 'low'} band "
                  f"({band}, {'2-16 kHz' if band.endswith('HF') else '0.1-2 kHz'})",
                  fontsize=9)
    ax.set_ylabel("Reef health (ordinal habitat label; jittered)", fontsize=9)
    ax.set_title("Reef health vs acoustic complexity\n"
                 f"Lamont et al. 2021 (Sulawesi reefs) - n={len(x)} recordings   "
                 f"Spearman rho={rho:.2f}, p={p_rho:.3g}   "
                 f"Kruskal-Wallis H={h_stat:.1f}, p={p_kw:.2g}", fontsize=11)
    ax.grid(alpha=0.2, axis="x", zorder=0)

    handles = [Line2D([], [], marker="o", linestyle="none", markersize=8,
                      markerfacecolor=c, markeredgecolor="black",
                      markeredgewidth=0.5, label=h)
               for h, c in HABITAT_COLORS.items()]
    handles += [
        Line2D([], [], marker="D", linestyle="none", markersize=7,
               markerfacecolor="white", markeredgecolor="black",
               label="habitat mean +/- 1 SD"),
        Line2D([], [], color="black", lw=1.4, ls="--",
               label=f"least-squares fit (slope={slope:+.3f})"),
    ]
    ax.legend(handles=handles, fontsize=8, loc="lower right", framealpha=0.95)

    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.text(0.5, 0.015,
             "Source: Raw_data_for_Lamont_et_al_2021_soundscape_recovery.xlsx, "
             "sheet 'Acoustic metrics'. Health labels are habitat classes validated by\n"
             "benthic-cover surveys, so y is ordinal, not a continuous health score. "
             "The trend is NOT monotone: Restored has the highest mean ACI, above Healthy.",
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--band", default="ACI_HF", choices=["ACI_HF", "ACI_LF"])
    args = ap.parse_args()

    seed_everything(1337)
    df = acoustic_feature_table()

    print(f"\n{'=' * 68}")
    print(f"REEF HEALTH vs ACOUSTIC COMPLEXITY ({args.band}) - Lamont 2021")
    print(f"{'=' * 68}")

    print(f"\nPer recording (n={len(df)}):")
    for band in ("ACI_HF", "ACI_LF"):
        rho, p = stats.spearmanr(df[band], df["habitat_code"])
        print(f"  {band} vs health code : Spearman rho={rho:+.3f}  p={p:.4g}")

    print(f"\n{args.band} by habitat (mean / SD / n):")
    hab = (df.groupby("Habitat type")[args.band]
             .agg(["mean", "std", "count"]).reindex(HABITAT_ORDER))
    print(hab.round(2).to_string())

    groups = [df.loc[df["Habitat type"] == h, args.band].dropna().to_numpy()
              for h in HABITAT_ORDER]
    h_stat, p_kw = stats.kruskal(*[g for g in groups if len(g)])
    print(f"\nKruskal-Wallis across 3 habitats: H={h_stat:.2f}  p={p_kw:.4g}")
    print("\nPairwise Mann-Whitney U:")
    print(pairwise_tests(df, args.band).round(4).to_string())

    path = plot(df, args.band)
    print(f"\nFigure saved -> {path}")
    print(f"             -> {path.with_suffix('.svg')}")


if __name__ == "__main__":
    main()
