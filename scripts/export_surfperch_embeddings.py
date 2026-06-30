"""Export SurfPerch embeddings for all CSE audio to artifacts/embeddings/.

This script runs in .venv-tf and writes numpy arrays to disk so the main
PyTorch/sklearn pipeline never needs TensorFlow — clean separation.

Output (artifacts/embeddings/surfperch_embeddings.npz)
-------------------------------------------------------
  X_embed   : (N, 1280) float32  — backbone embeddings (the primary feature)
  X_logits  : (N, 38)   float32  — reef-class log-probabilities
  paths     : (N,)      str      — source WAV file path
  offsets_s : (N,)      float32  — segment start time within the WAV (seconds)
  site      : (N,)      str      — CSE site label (naturel/passe/touriste)
  campaign  : (N,)      str      — recording campaign folder (2022_naturel_1, …)

Run from repo root:
    .venv-tf/Scripts/python.exe scripts/export_surfperch_embeddings.py
    .venv-tf/Scripts/python.exe scripts/export_surfperch_embeddings.py --limit 10 --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Suppress noisy TF/oneDNN logs
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
warnings.filterwarnings("ignore")

from reefhealth.paths import CSE_AUDIO_ROOT, SURFPERCH_SAVEDMODEL, EMBEDDINGS_DIR
from reefhealth.models.backbones.surfperch import (
    SURFPERCH_SR,
    SURFPERCH_SEGMENT_SAMPLES,
    SURFPERCH_EMBEDDING_DIM,
    SURFPERCH_REEF_CLASSES,
)

SEGMENT_SECONDS = SURFPERCH_SEGMENT_SAMPLES / SURFPERCH_SR  # 5.0
OUT_NPZ = EMBEDDINGS_DIR / "surfperch_embeddings.npz"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export SurfPerch embeddings for CSE audio.")
    p.add_argument("--dry-run", action="store_true",
                   help="Parse file list and print info; skip the model.")
    p.add_argument("--limit", type=int, default=None,
                   help="Process at most N WAV files (quick smoke test).")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--model-dir", default=str(SURFPERCH_SAVEDMODEL))
    p.add_argument("--out", default=str(OUT_NPZ))
    p.add_argument("--audio-root", default=str(CSE_AUDIO_ROOT))
    return p.parse_args()


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------
def load_and_segment(path: Path, target_sr: int) -> tuple[list[np.ndarray], list[float]]:
    """Load WAV, resample to target_sr, split into non-overlapping 5-s segments.

    Returns (segments, start_times_seconds).
    """
    import librosa

    y, _ = librosa.load(str(path), sr=target_sr, mono=True)
    seg_len = SURFPERCH_SEGMENT_SAMPLES
    segments, offsets = [], []
    for start in range(0, len(y) - seg_len + 1, seg_len):
        chunk = y[start : start + seg_len].astype(np.float32)
        # Peak normalise (SurfPerch expects normalised waveforms)
        peak = np.max(np.abs(chunk))
        if peak > 0:
            chunk = chunk / peak
        segments.append(chunk)
        offsets.append(float(start) / target_sr)
    return segments, offsets


def discover_wavs(root: Path, limit: int | None) -> list[Path]:
    wavs = sorted(root.rglob("*.wav"))
    if limit is not None:
        wavs = wavs[:limit]
    return wavs


def parse_meta(wav_path: Path, audio_root: Path) -> tuple[str, str]:
    """Extract (site, campaign) from the CSE folder convention YYYY_<site>_<N>."""
    try:
        parts = wav_path.relative_to(audio_root).parts
        folder = parts[0]          # e.g. "2022_naturel_1"
        tokens = folder.split("_")
        site = tokens[1] if len(tokens) > 1 else "unknown"
        campaign = folder
    except Exception:
        site, campaign = "unknown", "unknown"
    return site, campaign


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    audio_root = Path(args.audio_root)

    wavs = discover_wavs(audio_root, args.limit)
    print(f"Found {len(wavs)} WAV files under {audio_root}")
    if not wavs:
        print("ERROR: no WAV files found."); sys.exit(1)

    if args.dry_run:
        print("\nSample files:")
        for w in wavs[:8]:
            site, cam = parse_meta(w, audio_root)
            print(f"  [{site:12s}] {cam}  |  {w.name}")
        print(f"\n(dry-run: skipping model; would export to {args.out})")
        return

    # Load model
    from reefhealth.models.backbones.surfperch import SurfPerchBackbone
    backbone = SurfPerchBackbone(model_dir=args.model_dir, batch_size=args.batch_size)
    backbone._ensure_loaded()  # trigger early so errors surface before the long loop

    # Accumulators
    all_embeds:   list[np.ndarray] = []
    all_logits:   list[np.ndarray] = []
    all_paths:    list[str] = []
    all_offsets:  list[float] = []
    all_sites:    list[str] = []
    all_campaigns: list[str] = []

    n_files_ok, n_files_skip = 0, 0

    for i, wav_path in enumerate(wavs):
        site, campaign = parse_meta(wav_path, audio_root)
        try:
            segments, offsets = load_and_segment(wav_path, SURFPERCH_SR)
        except Exception as e:
            print(f"  SKIP [{i+1}/{len(wavs)}] {wav_path.name}: {e}")
            n_files_skip += 1
            continue

        if not segments:
            continue

        embeds, logits = backbone.embed_segments_batched(segments)
        all_embeds.append(embeds)
        all_logits.append(logits)
        all_paths.extend([str(wav_path)] * len(segments))
        all_offsets.extend(offsets)
        all_sites.extend([site] * len(segments))
        all_campaigns.extend([campaign] * len(segments))
        n_files_ok += 1

        if (i + 1) % 20 == 0 or i == 0:
            total_segs = sum(len(s) for s in all_embeds)
            print(f"  [{i+1}/{len(wavs)}] {wav_path.name}  "
                  f"segs_this={len(segments)}  total_segs={total_segs}")

    if not all_embeds:
        print("ERROR: no embeddings produced."); sys.exit(1)

    X_embed = np.concatenate(all_embeds, axis=0)
    X_logits = np.concatenate(all_logits, axis=0)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        str(out_path),
        X_embed=X_embed,
        X_logits=X_logits,
        paths=np.array(all_paths),
        offsets_s=np.array(all_offsets, dtype=np.float32),
        site=np.array(all_sites),
        campaign=np.array(all_campaigns),
    )
    print(f"\n{'='*60}")
    print(f"Saved {X_embed.shape[0]} segments from {n_files_ok} files")
    print(f"  embed dim : {X_embed.shape[1]}")
    print(f"  reef classes: {X_logits.shape[1]}")
    print(f"  skipped files: {n_files_skip}")
    print(f"  output: {out_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
