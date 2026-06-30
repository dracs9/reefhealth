# Reef Bioacoustics — Usage Guide

How to run the system and interpret what it produces. All commands assume the
project venv at `.venv` (Windows). Prefix Python calls with:

```powershell
.\.venv\Scripts\python.exe <script>
```

---

## 0. What this system does (and does not) claim

| Claim | Status |
|-------|--------|
| Detect reef **sound events** (fish calls, boat noise, etc.) from audio | ✅ **Validated — 0.85 balanced accuracy** on ReefSet ground truth |
| Characterise a reef's **soundscape** (dominant sounds, biophony vs boat noise) | ✅ Validated, derived from the detector |
| Output a 0–100 **reef health score** on Bora Bora (CSE) audio | ⚠️ **Not validated** — no in-domain health labels; treat as experimental |

The honest headline product is **#1 + #2**. The health score is research-stage
and should not be reported as a measured reef-health value on CSE audio. See
`ROADMAP.md` for why (no paired audio+health labels for Bora Bora).

---

## 1. The trained models (already built)

| File | What it is |
|------|------------|
| `artifacts/checkpoints/reefset_embedding_probe.pkl` | The sound-event detector (SurfPerch embeddings → 37 reef sound classes). 0.85 balanced acc. |
| `artifacts/checkpoints/index_health_logistic_regression.pkl` | The index→health model (trained on Lamont 2021, n=91). |

Both load automatically in the inference pipeline. You only need to retrain if
you change features or data.

---

## 2. Run inference on field audio (the main demo)

```powershell
# 4 files per site (quick demo, ~1 min after model load)
.\.venv\Scripts\python.exe scripts\run_inference.py --per-site 4

# One specific file, with a per-segment timeline
.\.venv\Scripts\python.exe scripts\run_inference.py --file "datasets\CoralSoundExplorer\audio\audio\2022_naturel_1\data_filtree\<file>.wav"

# Whole dataset (1305 files — slow, run in background)
.\.venv\Scripts\python.exe scripts\run_inference.py --all
```

**Outputs:**
- `artifacts/inference_results.csv` — one row per recording with: `dominant_sound`,
  `biophony_frac`, `anthrop_frac` (boat/mechanical noise), `Phonic richness`,
  ACI/SPL indices, and the (experimental) health score.
- `artifacts/figures/inference/health_by_site.png`
- `artifacts/figures/inference/feature_distributions.png`
- `artifacts/figures/inference/timeseries_*.png` — sound over time within a file.

**The key columns to look at:** `dominant_sound` and `anthrop_frac`. Example from
the demo run — the navigation channel ("passe") shows ~2× the boat noise of the
natural site, which is the kind of real, defensible result this system produces.

---

## 3. Validate / re-demonstrate the detector

```powershell
# Show the detector's accuracy on held-out ReefSet clips
.\.venv\Scripts\python.exe scripts\validate_surfperch_reefset.py --per-class 80
```

**Outputs:**
- Top-1/3/5 accuracy printed to console
- `artifacts/figures/reefset_validation/per_class_accuracy.png`
- `artifacts/figures/reefset_probe/confusion_matrix.png` (from training)

This is your evidence that the detector works — useful when someone asks
"how do you know it's right?"

---

## 4. Retrain the detector (only if needed)

```powershell
# Re-extract embeddings + retrain (slow: embeds ~5000 clips)
.\.venv\Scripts\python.exe scripts\train_reefset_probe.py --per-class 150

# Retrain instantly from cached embeddings (after the first run)
.\.venv\Scripts\python.exe scripts\train_reefset_probe.py --reuse-cache
```

---

## 5. Health-model benchmark (Lamont 2021 ground truth)

```powershell
# Compare all estimators + feature sets, save the best
.\.venv\Scripts\python.exe scripts\train_health_model.py --save-best
```

**Outputs:** `artifacts/figures/training/*.png`,
`artifacts/experiments/*.csv`. Reports LOSO-CV balanced accuracy (~0.43) — a
pessimistic lower bound due to the confounded 3-site design. Always report this
with the caveat, never as a headline accuracy.

---

## Pipeline at a glance

```
WAV ─► load + segment (5 s @ 32 kHz, native SR for indices)
     ─► SurfPerch embeddings (1280-d, frozen)
     ─► ReefSet probe ──► sound classes ──► soundscape profile  ✅ validated
                                        └─► fish-call features ─┐
     ─► ACI / SPL indices ──────────────────────────────────────┼─► health model ⚠️ experimental
                                                                 ─►  (0–100 score)
```
