"""Exploratory data analysis for the Lamont 2021 acoustic metrics.

Produces publication-quality figures saved to artifacts/figures/lamont_eda/.

Key findings from the data audit (hardcoded as module-level notes):
  * Design is confounded: Badi has only Healthy+Restored; Salisi has only Degraded.
    Leave-one-site-out CV therefore tests on unseen habitat×site combinations.
  * Phonic richness and Knock presence are the strongest habitat discriminators.
  * Healthy and Restored are acoustically similar; Degraded is clearly distinct.
  * SPL (LF and HF) has negligible discriminatory power.
  * Coral cover (from benthic surveys) validates the acoustic habitat labels.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from reefhealth.datasets.lamont2021 import (
    acoustic_feature_table,
    load,
    ACOUSTIC_INDEX_COLS,
    FISH_SOUND_TYPES,
    HABITAT_ORDER,
)
from reefhealth.paths import FIGURES_DIR

# Colour scheme — consistent across all figures
HABITAT_COLORS = {
    "Degraded": "#d62728",
    "Restored": "#ff7f0e",
    "Healthy": "#2ca02c",
}
FIG_DIR = FIGURES_DIR / "lamont_eda"


# ---------------------------------------------------------------------------
# Statistical tests
# ---------------------------------------------------------------------------
def kruskal_wallis_table(df: pd.DataFrame) -> pd.DataFrame:
    """Kruskal-Wallis H test for each continuous index across the 3 habitats.

    Non-parametric; appropriate for the small, non-Gaussian samples here.
    Returns a DataFrame with H statistic and p-value for each feature.
    """
    continuous = list(ACOUSTIC_INDEX_COLS)
    rows = []
    for col in continuous:
        groups = [df.loc[df["Habitat type"] == h, col].dropna().values for h in HABITAT_ORDER]
        h_stat, p_val = stats.kruskal(*[g for g in groups if len(g) > 0])
        rows.append({"feature": col, "H_stat": h_stat, "p_value": p_val,
                     "significant": p_val < 0.05})
    return pd.DataFrame(rows).set_index("feature")


def pairwise_mannwhitney(df: pd.DataFrame, feature: str) -> pd.DataFrame:
    """Mann-Whitney U tests for all pairs of habitats on a single feature."""
    pairs, u_stats, p_vals = [], [], []
    habitats = list(HABITAT_ORDER)
    for i, h1 in enumerate(habitats):
        for h2 in habitats[i + 1:]:
            g1 = df.loc[df["Habitat type"] == h1, feature].dropna().values
            g2 = df.loc[df["Habitat type"] == h2, feature].dropna().values
            u, p = stats.mannwhitneyu(g1, g2, alternative="two-sided")
            pairs.append(f"{h1} vs {h2}")
            u_stats.append(u)
            p_vals.append(p)
    return pd.DataFrame({"pair": pairs, "U": u_stats, "p_value": p_vals,
                         "significant_bonf": np.array(p_vals) < 0.05 / len(pairs)
                         }).set_index("pair")


def spearman_vs_coral_cover(df_acoustic: pd.DataFrame,
                             df_benthic: pd.DataFrame) -> pd.DataFrame:
    """Spearman correlations between acoustic indices and mean coral cover.

    Acoustic metrics and benthic surveys are linked at the (Site, Habitat) level
    (no per-recording coral-cover measurement exists). We therefore aggregate
    both tables to the 9 unique (Site, Habitat) combinations before correlating.
    """
    coral_cols = ["Massive", "Foliose", "Branching", "D&T Acropora", "Br. Acropora"]
    df_b = df_benthic.copy()
    df_b["total_coral"] = df_b[coral_cols].sum(axis=1)
    # Normalise site names — the workbook has a typo "Salisih" vs "Salisi"
    df_b["Site"] = df_b["Site"].str.strip().replace({"Salisih": "Salisi"})
    coral_agg = df_b.groupby(["Site", "Habitat type"])["total_coral"].mean().reset_index()  # pyright: ignore[reportAttributeAccessIssue]

    # Aggregate acoustic indices to (Site, Habitat) means
    acoustic_agg = df_acoustic.groupby(["Site", "Habitat type"])[list(ACOUSTIC_INDEX_COLS)].mean().reset_index()  # pyright: ignore[reportAttributeAccessIssue]

    merged = acoustic_agg.merge(coral_agg, on=["Site", "Habitat type"], how="inner")

    rows = []
    for col in ACOUSTIC_INDEX_COLS:
        r, p = stats.spearmanr(merged[col], merged["total_coral"])
        rows.append({"feature": col, "spearman_r": r, "p_value": p})
    return pd.DataFrame(rows).set_index("feature").round(3)


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def plot_index_distributions(df: pd.DataFrame, out_dir: Path = FIG_DIR) -> Path:
    """Violin + strip plots for each continuous index, stratified by habitat.

    Annotates each panel with the Kruskal-Wallis p-value so the figure is
    self-documenting.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    kw = kruskal_wallis_table(df)
    p_values = kw["p_value"].to_dict()

    n_cols = len(ACOUSTIC_INDEX_COLS)
    fig, axes = plt.subplots(1, n_cols, figsize=(4 * n_cols, 5), sharey=False)
    fig.suptitle("Acoustic Indices by Reef Habitat (Lamont 2021)", fontsize=13, y=1.02)

    for ax, col in zip(axes, ACOUSTIC_INDEX_COLS):
        groups = [df.loc[df["Habitat type"] == h, col].dropna().values for h in HABITAT_ORDER]
        colors = [HABITAT_COLORS[h] for h in HABITAT_ORDER]

        parts = ax.violinplot(groups, positions=range(len(HABITAT_ORDER)),
                              showmedians=True, showextrema=False)
        for pc, color in zip(parts["bodies"], colors):
            pc.set_facecolor(color)
            pc.set_alpha(0.6)
        parts["cmedians"].set_color("black")
        parts["cmedians"].set_linewidth(2)

        # Strip plot overlay (shows individual points)
        for j, (grp, color) in enumerate(zip(groups, colors)):
            jitter = np.random.default_rng(42).uniform(-0.08, 0.08, size=len(grp))
            ax.scatter(j + jitter, grp, color=color, s=18, alpha=0.7, zorder=3)

        ax.set_xticks(range(len(HABITAT_ORDER)))
        ax.set_xticklabels(HABITAT_ORDER, rotation=25, ha="right", fontsize=9)
        ax.set_title(col, fontsize=10)
        p = float(p_values[col])
        ax.set_xlabel(f"KW p={p:.3f}{'*' if p < 0.05 else ''}", fontsize=8)

    fig.tight_layout()
    path = out_dir / "index_distributions.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_fish_call_heatmap(df: pd.DataFrame, out_dir: Path = FIG_DIR) -> Path:
    """Heatmap of fish-call-type presence rates by habitat."""
    out_dir.mkdir(parents=True, exist_ok=True)

    pres = df.groupby("Habitat type")[list(FISH_SOUND_TYPES)].mean()
    pres = pres.loc[list(HABITAT_ORDER)]   # enforce ordinal row order (list, not tuple)  # pyright: ignore[reportAttributeAccessIssue]

    fig, ax = plt.subplots(figsize=(11, 3.5))
    im = ax.imshow(pres.values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=0.6)
    plt.colorbar(im, ax=ax, label="Presence rate")

    ax.set_xticks(range(len(FISH_SOUND_TYPES)))
    ax.set_xticklabels(FISH_SOUND_TYPES, rotation=45, ha="right", fontsize=9)
    ax.set_yticks(range(len(HABITAT_ORDER)))
    ax.set_yticklabels(HABITAT_ORDER, fontsize=10)

    for i, row in enumerate(pres.values):
        for j, val in enumerate(row):
            ax.text(j, i, f"{val:.2f}", ha="center", va="center",
                    fontsize=7.5, color="black" if val < 0.35 else "white")

    ax.set_title("Fish-call-type Presence Rate by Habitat (Lamont 2021)", fontsize=11)
    fig.tight_layout()
    path = out_dir / "fish_call_heatmap.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_phonic_richness_by_site(df: pd.DataFrame, out_dir: Path = FIG_DIR) -> Path:
    """Phonic richness strip+boxplot, faceted by site — shows site confound."""
    out_dir.mkdir(parents=True, exist_ok=True)

    sites = df["Site"].unique()
    fig, axes = plt.subplots(1, len(sites), figsize=(4 * len(sites), 4.5), sharey=True)
    fig.suptitle("Phonic Richness by Site × Habitat (Lamont 2021)\n"
                 "(Note: Badi has no Degraded; Salisi has no Healthy/Restored)",
                 fontsize=10)

    for ax, site in zip(axes, sites):
        site_df = df[df["Site"] == site]
        habitats_present = [h for h in HABITAT_ORDER if h in site_df["Habitat type"].values]  # pyright: ignore[reportAttributeAccessIssue]
        for j, hab in enumerate(habitats_present):
            vals = site_df.loc[site_df["Habitat type"] == hab, "Phonic richness"].values
            jitter = np.random.default_rng(0).uniform(-0.1, 0.1, size=len(vals))
            ax.scatter(j + jitter, vals, color=HABITAT_COLORS[hab], s=30, alpha=0.8)
            ax.boxplot(vals, positions=[j], widths=0.3,
                       patch_artist=True,
                       boxprops=dict(facecolor=HABITAT_COLORS[hab], alpha=0.3),
                       medianprops=dict(color="black", linewidth=2),
                       whiskerprops=dict(color="gray"),
                       capprops=dict(color="gray"),
                       flierprops=dict(marker=""))
        ax.set_title(site, fontsize=10)
        ax.set_xticks(range(len(habitats_present)))
        ax.set_xticklabels(habitats_present, rotation=20, ha="right", fontsize=9)
        if ax == axes[0]:
            ax.set_ylabel("Phonic richness", fontsize=9)

    fig.tight_layout()
    path = out_dir / "phonic_richness_by_site.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_coral_cover_vs_aci(df_acoustic: pd.DataFrame,
                            df_benthic: pd.DataFrame,
                            out_dir: Path = FIG_DIR) -> Path:
    """Scatter: mean ACI_HF per (Site, Habitat) vs mean coral cover %.

    This is the index→ecology validation: confirms the acoustic labels track
    measured reef condition.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    coral_cols = ["Massive", "Foliose", "Branching", "D&T Acropora", "Br. Acropora"]
    df_b = df_benthic.copy()
    df_b["total_coral"] = df_b[coral_cols].sum(axis=1)
    df_b["Site"] = df_b["Site"].str.strip().replace({"Salisih": "Salisi"})
    coral_agg = df_b.groupby(["Site", "Habitat type"])["total_coral"].mean().reset_index()  # pyright: ignore[reportAttributeAccessIssue]

    agg = df_acoustic.groupby(["Site", "Habitat type"])[["ACI_HF", "ACI_LF", "Phonic richness"]].mean().reset_index()  # pyright: ignore[reportAttributeAccessIssue]
    merged = agg.merge(coral_agg, on=["Site", "Habitat type"], how="inner")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for ax, feat in zip(axes, ["ACI_HF", "Phonic richness"]):
        for _, row in merged.iterrows():
            color = HABITAT_COLORS.get(row["Habitat type"], "gray")  # pyright: ignore[reportArgumentType, reportCallIssue]
            ax.scatter(row["total_coral"], row[feat], color=color, s=120,
                       edgecolors="black", linewidths=0.6, zorder=3)
            ax.annotate(f"{row['Site'][:3]}-{row['Habitat type'][:3]}",
                        (row["total_coral"], row[feat]),
                        textcoords="offset points", xytext=(5, 3), fontsize=7)

        r, p = stats.spearmanr(merged["total_coral"], merged[feat])
        ax.set_xlabel("Mean coral cover (%) per site×habitat", fontsize=9)
        ax.set_ylabel(feat, fontsize=9)
        ax.set_title(f"{feat} vs Coral Cover\nSpearman r={r:.2f}  p={p:.3f}", fontsize=10)

    # Shared legend
    handles = [plt.scatter([], [], color=c, s=80, label=h)
               for h, c in HABITAT_COLORS.items()]
    axes[-1].legend(handles=handles, title="Habitat", fontsize=8)
    fig.suptitle("Acoustic Indices vs Benthic Coral Cover (Lamont 2021)", fontsize=11)
    fig.tight_layout()
    path = out_dir / "acoustic_vs_coral_cover.png"
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def run_full_eda(save_figures: bool = True) -> dict:
    """Run the complete EDA pipeline.

    Returns a dict of DataFrames with all statistics for downstream use.
    """
    data = load()
    df = acoustic_feature_table()

    kw = kruskal_wallis_table(df)
    spear = spearman_vs_coral_cover(df, data.benthic_cover)

    print("=== Kruskal-Wallis (3-class) ===")
    print(kw.round(3).to_string())
    print("\n=== Spearman r vs Coral Cover ===")
    print(spear.to_string())

    print("\n=== Pairwise Mann-Whitney: ACI_HF ===")
    print(pairwise_mannwhitney(df, "ACI_HF").round(3).to_string())
    print("\n=== Pairwise Mann-Whitney: Phonic richness ===")
    print(pairwise_mannwhitney(df, "Phonic richness").round(3).to_string())

    if save_figures:
        plot_index_distributions(df)
        plot_fish_call_heatmap(df)
        plot_phonic_richness_by_site(df)
        plot_coral_cover_vs_aci(df, data.benthic_cover)
        print(f"\nFigures saved to {FIG_DIR}")

    return {"kruskal_wallis": kw, "spearman_coral": spear, "acoustic_df": df}
