"""Run end-to-end reef health inference on CoralSoundExplorer audio.

Usage
-----
    # Quick smoke test (3 files per site)
    python scripts/run_inference.py --per-site 3

    # Full dataset
    python scripts/run_inference.py --all

    # Single file
    python scripts/run_inference.py --file path/to/file.wav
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
import seaborn as sns

from reefhealth.datasets.coral_sound_explorer import index_recordings
from reefhealth.inference.pipeline import ReefHealthPipeline
from reefhealth.health.index_health import CLASS_NAMES
from reefhealth.paths import FIGURES_DIR, ensure_output_dirs
from reefhealth.utils import get_logger, seed_everything

log = get_logger("inference")
FIG_DIR = FIGURES_DIR / "inference"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group()
    g.add_argument("--per-site", type=int, default=3,
                   help="Files per CSE site (naturel/passe/touriste). Default 3.")
    g.add_argument("--all", action="store_true", help="Run on all 1305 files.")
    g.add_argument("--file", type=str, help="Path to a single WAV file.")
    p.add_argument("--estimator", default="logistic_regression")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--out-csv", default=str(ROOT / "artifacts" / "inference_results.csv"))
    return p.parse_args()


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def plot_health_by_site(df: pd.DataFrame) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    site_order = ["naturel", "passe", "touriste"]
    colors = {"naturel": "#2ca02c", "passe": "#ff7f0e", "touriste": "#d62728"}

    # Panel 1: health score distribution per site
    ax = axes[0]
    sns.violinplot(data=df, x="site", y="health_score", order=site_order,
                   palette=colors, inner="box", ax=ax, cut=0)
    ax.axhline(33, color="gray", linestyle="--", alpha=0.5, linewidth=0.8)
    ax.axhline(66, color="gray", linestyle="--", alpha=0.5, linewidth=0.8)
    ax.set_ylim(0, 100)
    ax.set_title("Reef Health Score by CSE Site\n(site = recording location, not validated health)", fontsize=9)
    ax.set_xlabel("")
    ax.set_ylabel("Health Score (0–100)")

    # Panel 2: stacked bar of predicted class per site
    ax = axes[1]
    class_colors = {"Degraded": "#d62728", "Restored": "#ff7f0e", "Healthy": "#2ca02c"}
    bottom = np.zeros(len(site_order))
    counts = df.groupby(["site", "predicted_class"]).size().unstack(fill_value=0)
    totals = counts.sum(axis=1)
    fracs = counts.div(totals, axis=0)

    for cls in CLASS_NAMES:
        if cls in fracs.columns:
            vals = [fracs.loc[s, cls] if s in fracs.index else 0 for s in site_order]
            ax.bar(site_order, vals, bottom=bottom, label=cls,
                   color=class_colors[cls], alpha=0.85)
            bottom += np.array(vals)

    ax.set_ylim(0, 1)
    ax.set_ylabel("Fraction of recordings")
    ax.set_title("Predicted Habitat Class Distribution per Site", fontsize=9)
    ax.legend(fontsize=8)

    fig.suptitle("SurfPerch + Lamont Index Bridge — CSE Inference Results", fontsize=11)
    fig.tight_layout()
    path = FIG_DIR / "health_by_site.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_feature_distributions(df: pd.DataFrame) -> None:
    """Per-site box plot of key features."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    features = ["ACI_HF", "ACI_LF", "Phonic richness"]
    fig, axes = plt.subplots(1, len(features), figsize=(4 * len(features), 4.5))
    site_order = ["naturel", "passe", "touriste"]
    colors = {"naturel": "#2ca02c", "passe": "#ff7f0e", "touriste": "#d62728"}

    present_sites = [s for s in site_order if s in df["site"].unique()]
    for ax, feat in zip(axes, features):
        if feat not in df.columns:
            continue
        sns.boxplot(data=df, x="site", y=feat, order=present_sites,
                    hue="site", hue_order=present_sites, palette=colors,
                    legend=False, ax=ax, width=0.5)
        ax.set_title(feat, fontsize=10)
        ax.set_xlabel("")
    fig.suptitle("Acoustic Features by CSE Site", fontsize=11)
    fig.tight_layout()
    path = FIG_DIR / "feature_distributions.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved → %s", path)


def plot_time_series(result, out_dir: Path) -> None:
    """Health score over time for a single recording."""
    ts = result.time_series_df()
    fig, ax = plt.subplots(figsize=(10, 3.5))
    ax.plot(ts["offset_s"], ts["health_score"], color="#1f77b4", linewidth=1.5)
    ax.fill_between(ts["offset_s"], 0, ts["health_score"], alpha=0.15, color="#1f77b4")
    ax.axhline(33, color="red", linestyle="--", alpha=0.5, linewidth=0.8)
    ax.axhline(66, color="green", linestyle="--", alpha=0.5, linewidth=0.8)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Health Score")
    ax.set_title(f"Health Score Over Time — {result.path.name}\n"
                 f"Recording-level: {result.health_score:.1f} ({result.predicted_class})",
                 fontsize=9)
    fig.tight_layout()
    path = out_dir / f"timeseries_{result.path.stem[:40]}.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Saved time-series → %s", path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    seed_everything(1337)
    ensure_output_dirs()

    log.info("Loading pipeline (estimator=%s) …", args.estimator)
    pipe = ReefHealthPipeline.from_checkpoint(
        estimator_name=args.estimator, batch_size=args.batch_size
    )

    # ---- Build file list ------------------------------------------------
    if args.file:
        wav = Path(args.file)
        log.info("Single-file mode: %s", wav)
        result = pipe.run(wav)
        print(result.summary())
        FIG_DIR.mkdir(parents=True, exist_ok=True)
        plot_time_series(result, FIG_DIR)
        return

    manifest = index_recordings()
    log.info("Manifest: %d files across %s sites",
             len(manifest), list(manifest["site"].unique()))

    if not args.all:
        # Sample per_site files from each site. Use groupby().head() (NOT
        # .apply) so the grouping column "site" is preserved as a column.
        manifest = (
            manifest.groupby("site", group_keys=False)
            .head(args.per_site)
            .reset_index(drop=True)
        )
        log.info("Sampled %d files (%d per site)", len(manifest), args.per_site)

    # ---- Run inference --------------------------------------------------
    log.info("Running pipeline …")
    df = pipe.run_manifest(manifest, verbose=True)

    if df.empty:
        log.error("No results produced.")
        return

    # ---- Summary --------------------------------------------------------
    print(f"\n{'='*60}")
    print("INFERENCE SUMMARY")
    print(f"{'='*60}")
    print(df.groupby("site")[["health_score"]].agg(["mean", "std", "min", "max"]).round(1).to_string())
    print("\nPredicted class distribution:")
    print(df.groupby(["site", "predicted_class"]).size().to_string())
    print("\nKey features by site:")
    print(df.groupby("site")[["ACI_HF", "ACI_LF", "Phonic richness"]].mean().round(2).to_string())  # pyright: ignore[reportArgumentType, reportAttributeAccessIssue]

    # ---- Save -----------------------------------------------------------
    out_csv = Path(args.out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)
    log.info("Results saved → %s", out_csv)

    # ---- Plots ----------------------------------------------------------
    plot_health_by_site(df)
    plot_feature_distributions(df)

    # Time-series plot for first file of each site
    for site in df["site"].unique():
        first_row = manifest[manifest["site"] == site].iloc[0]
        try:
            res = pipe.run(first_row["path"], site=site)
            plot_time_series(res, FIG_DIR)
        except Exception as e:
            log.warning("Time-series plot failed for %s: %s", site, e)


if __name__ == "__main__":
    main()
