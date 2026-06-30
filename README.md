# reefhealth — Coral Reef Health from Underwater Bioacoustics

Research-grade pipeline that estimates **coral-reef ecological health** from
hydrophone audio — not merely classifying sounds, but mapping soundscapes to a
**Reef Health Score (0–100)** / class (Healthy / Restored / Degraded).

```
hydrophone audio
  → preprocessing (resample 32 kHz, segment, normalise)
  → SurfPerch embeddings (frozen)  +  ecoacoustic indices (ACI, BI, NDSI, H, SPL)
  → sound-event detection (fish calls, snapping shrimp, boat noise)
  → ecological features (diversity, activity, anthropogenic noise)
  → health model  (validated on Lamont 2021 ground truth)
  → Reef Health Score
```

See **[ROADMAP.md](ROADMAP.md)** for the design rationale and ranked plan, and
the **scientific framing** section there — recording-site labels are *not* health
labels; validated labels come from the Lamont 2021 dataset only.

## Layout
```
reefhealth/            installable package
  config.py            typed, YAML-overridable experiment config
  paths.py             canonical data / model / artifact locations
  datasets/            lamont2021 (ground truth) · coral_sound_explorer · reefset
  preprocessing/       audio I/O, segmentation
  features/            ecoacoustic_indices (+ later: embeddings)
  models/backbones/    surfperch wrapper (frozen extractor)
  health/              index → health model (the bridge)
  training/ evaluation/ inference/   (filled per ROADMAP)
  utils/               seeding, logging, device
configs/               YAML override files (default.yaml)
scripts/               entry points (smoke_test.py, ...)
datasets/              raw data (CoralSoundExplorer audio, Lamont xlsx, ReefSet meta)
surfperch-tensorflow2-1-v1/   local SurfPerch SavedModel
legacy/                previous prototype (src/, reef_acoustic_pipeline.py) — archived
artifacts/             outputs: embeddings, checkpoints, logs, figures (gitignored)
```

## Setup
```bash
# main (PyTorch) environment
pip install -e .

# SurfPerch backbone — install TF, ideally in a SEPARATE env (see ROADMAP)
pip install -e .[tf]
```

## Verify the skeleton
```bash
python scripts/smoke_test.py
```
Checks imports, the config round-trip, and that the Lamont ground-truth loader
yields a finite feature matrix with the expected 3 habitat classes.
