"""Figure 4 — model accuracy comparison (bar chart).

Every number is READ from a file that a training run already wrote; nothing is
retrained and nothing is hardcoded:

  * Section A — six sklearn classifiers on the Lamont 91-row acoustic-index
    table, 3-class (Degraded/Restored/Healthy), leave-one-site-out CV.
    Source: artifacts/experiments/model_comparison.csv (scripts/train_health_model.py)
    Chance = 1/3.

  * Section B — Williams 128-d CNN embeddings + calibrated logistic-regression
    probe, binary Healthy/Degraded, trained on the mixed-condition site and
    tested on unseen sites.
    Source: artifacts/checkpoints/williams_health_indo_pretrained.pkl
            (scripts/train_health_williams.py)
    Chance = 1/2.

The two sections are DIFFERENT tasks and label spaces, so they get their own
chance lines and a divider. No CNN is trained in this project — "CNN embeddings"
are frozen pretrained features with a linear probe on top.

Usage
-----
    python scripts/plot_model_comparison.py
"""

from __future__ import annotations

import pickle
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from reefhealth.health.eda import HABITAT_COLORS
from reefhealth.paths import CHECKPOINTS_DIR, REPO_ROOT
from reefhealth.utils import get_logger, seed_everything

log = get_logger("model_comparison")

OUT_DIR = REPO_ROOT / "assets" / "docs"
STEM = "model_accuracy_comparison"

COMPARISON_CSV = REPO_ROOT / "artifacts" / "experiments" / "model_comparison.csv"
WILLIAMS_PKL = CHECKPOINTS_DIR / "williams_health_indo_pretrained.pkl"

DISPLAY_NAMES = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "gradient_boosting": "Gradient Boosting",
    "svm_rbf": "SVM (RBF)",
    "logistic_regression": "Logistic Regression",
    "mlp": "MLP (64-32 dense)",
}

BAR_GREY = "#7b8794"
BAR_GREY_BEST = "#3d4852"


@dataclass
class Bar:
    label: str
    value: float
    source: str
    auc: float | None = None   # only the embedding models have a stored AUC


@dataclass
class Section:
    title: str
    subtitle: str
    chance: float
    bars: list[Bar]
    color: str
    color_best: str


# ---------------------------------------------------------------------------
def load_index_classifiers() -> list[Bar]:
    if not COMPARISON_CSV.exists():
        raise FileNotFoundError(
            f"{COMPARISON_CSV} not found. Regenerate it with:\n"
            r"    .\.venv\Scripts\python.exe scripts\train_health_model.py"
        )
    df = pd.read_csv(COMPARISON_CSV).sort_values("balanced_accuracy")
    return [Bar(label=DISPLAY_NAMES.get(r.estimator, r.estimator),  # pyright: ignore[reportArgumentType, reportAttributeAccessIssue]
                value=float(r.balanced_accuracy),  # pyright: ignore[reportAttributeAccessIssue]
                source=COMPARISON_CSV.name)
            for r in df.itertuples()]


def load_embedding_models() -> list[Bar]:
    if not WILLIAMS_PKL.exists():
        raise FileNotFoundError(
            f"{WILLIAMS_PKL} not found. Regenerate it with:\n"
            r"    .\.venv\Scripts\python.exe scripts\train_health_williams.py"
        )
    with open(WILLIAMS_PKL, "rb") as fh:
        meta = pickle.load(fh)
    missing = {"crosssite_seg_auc"} - set(meta)
    if missing:
        raise KeyError(
            f"{WILLIAMS_PKL.name} predates the {sorted(missing)} field. Regenerate with:\n"
            r"    .\.venv\Scripts\python.exe scripts\train_health_williams.py"
        )
    bars = [
        Bar("CNN embeddings + LR probe\n(segment level)",
            float(meta["crosssite_seg_bal_acc"]), WILLIAMS_PKL.name,
            auc=float(meta["crosssite_seg_auc"])),
        Bar("CNN embeddings + LR probe\n(reef-plot level)",
            float(meta["crosssite_reef_bal_acc"]), WILLIAMS_PKL.name,
            auc=float(meta["crosssite_reef_auc"])),
    ]
    return sorted(bars, key=lambda b: b.value)


# ---------------------------------------------------------------------------
def plot(sections: list[Section], out_dir: Path = OUT_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(11.5, 7.0))

    gap = 1.2
    y = 0.0
    ticks, ticklabels = [], []

    for section in sections:
        y_start = y
        best = max(b.value for b in section.bars)
        for bar in section.bars:
            color = section.color_best if bar.value == best else section.color
            if bar.auc is None:
                ax.barh(y, bar.value, height=0.68, color=color,
                        edgecolor="black", linewidth=0.5, zorder=3)
                ax.text(bar.value + 0.012, y, f"{bar.value:.2f}",
                        va="center", fontsize=9, fontweight="bold", zorder=4)
            else:
                # Two metrics for the embedding models: balanced accuracy and AUC.
                ax.barh(y + 0.18, bar.value, height=0.34, color=color,
                        edgecolor="black", linewidth=0.5, zorder=3)
                ax.text(bar.value + 0.012, y + 0.18, f"{bar.value:.2f} bal-acc",
                        va="center", fontsize=8.5, fontweight="bold", zorder=4)
                ax.barh(y - 0.18, bar.auc, height=0.34, color=color, alpha=0.45,
                        edgecolor="black", linewidth=0.5, hatch="//", zorder=3)
                ax.text(bar.auc + 0.012, y - 0.18, f"{bar.auc:.2f} AUC",
                        va="center", fontsize=8.5, zorder=4)
            ticks.append(y)
            ticklabels.append(bar.label)
            y += 1.0
        y_end = y - 1.0

        # Chance line spans ONLY this section — the two tasks have different
        # chance levels, so a full-width axvline would be wrong.
        ax.plot([section.chance, section.chance], [y_start - 0.55, y_end + 0.55],
                color="#d62728", ls="--", lw=1.4, zorder=5)
        ax.text(section.chance, y_end + 0.62, f"chance {section.chance:.2f}",
                color="#d62728", fontsize=8, ha="center", va="bottom", zorder=5)

        # Section heading, above the group
        ax.text(0.995, y_end + 0.62, section.title,
                transform=ax.get_yaxis_transform(which="grid"),
                ha="right", va="bottom", fontsize=10, fontweight="bold")
        ax.text(0.995, y_end + 0.30, section.subtitle,
                transform=ax.get_yaxis_transform(which="grid"),
                ha="right", va="bottom", fontsize=8, color="#444444")

        y += gap

    # Divider between the two sections
    n_lower = len(sections[0].bars)
    ax.axhline(n_lower - 1 + (gap / 2.0) + 0.5, color="black", lw=1.0, ls=":", alpha=0.6)

    ax.set_yticks(ticks)
    ax.set_yticklabels(ticklabels, fontsize=9)
    ax.set_xlim(0, 1.0)
    ax.set_ylim(-0.8, y - gap + 1.15)
    ax.set_xlabel("Score (balanced accuracy; AUC where stored)", fontsize=10)
    ax.grid(alpha=0.25, axis="x", zorder=0)
    ax.set_axisbelow(True)

    ax.legend(handles=[
        Line2D([], [], color="#d62728", ls="--", lw=1.4,
               label="chance level for that task"),
        Patch(facecolor=HABITAT_COLORS["Healthy"], edgecolor="black", linewidth=0.5,
              label="balanced accuracy"),
        Patch(facecolor=HABITAT_COLORS["Healthy"], alpha=0.45, hatch="//",
              edgecolor="black", linewidth=0.5,
              label="AUC (stored for the embedding models only)"),
    ], fontsize=8, loc="lower right")

    fig.suptitle("Reef-health model comparison — balanced accuracy and AUC", fontsize=13)
    fig.tight_layout(rect=(0, 0.115, 1, 0.97))
    fig.text(0.5, 0.015,
             "Sources: artifacts/experiments/model_comparison.csv (6 classifiers, Lamont "
             "acoustic indices, 3-class, leave-one-site-out, n=91) and\n"
             "artifacts/checkpoints/williams_health_indo_pretrained.pkl (Williams "
             "embeddings, binary, train on mixed-condition site -> test on unseen sites, "
             "n=3,336).\n"
             "The two sections are different tasks and label spaces, so bar lengths are "
             "NOT comparable across the divider - each has its own chance line. No CNN is "
             "trained in this\nproject: 'CNN embeddings' are frozen pretrained features "
             "with a linear probe on top.\nAUC is stored only for the embedding models; "
             "the index-classifier benchmark records balanced accuracy and macro F1 only.",
             ha="center", fontsize=7.5, color="#444444")

    png = out_dir / f"{STEM}.png"
    svg = out_dir / f"{STEM}.svg"
    fig.savefig(png, dpi=200)
    fig.savefig(svg)
    plt.close(fig)
    log.info("Saved -> %s", png)
    log.info("Saved -> %s", svg)
    return png


# ---------------------------------------------------------------------------
def main() -> None:
    seed_everything(1337)

    sections = [
        Section(
            title="Hand-computed acoustic indices",
            subtitle="3-class (Degraded/Restored/Healthy), leave-one-site-out, n=91",
            chance=1 / 3,
            bars=load_index_classifiers(),
            color=BAR_GREY,
            color_best=BAR_GREY_BEST,
        ),
        Section(
            title="Learned CNN embeddings",
            subtitle="binary (Healthy/Degraded), cross-site (unseen reefs), n=3,336",
            chance=0.5,
            bars=load_embedding_models(),
            color="#7fc97f",
            color_best=HABITAT_COLORS["Healthy"],
        ),
    ]

    print(f"\n{'=' * 78}")
    print("MODEL ACCURACY COMPARISON (balanced accuracy)")
    print(f"{'=' * 78}")
    for section in sections:
        print(f"\n{section.title} — {section.subtitle}   [chance {section.chance:.3f}]")
        for bar in sorted(section.bars, key=lambda b: -b.value):
            flag = "  <- above chance" if bar.value > section.chance else ""
            auc = f"  AUC={bar.auc:.3f}" if bar.auc is not None else ""
            print(f"  {bar.label.replace(chr(10), ' '):42s} {bar.value:.3f}{auc}"
                  f"   [{bar.source}]{flag}")

    path = plot(sections)
    print(f"\nFigure saved -> {path}")
    print(f"             -> {path.with_suffix('.svg')}")


if __name__ == "__main__":
    main()
