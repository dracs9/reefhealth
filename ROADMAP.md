# Reef Health Bioacoustics — Roadmap

Living document. Ranked by expected impact. The guiding architecture is the
**index → health bridge**: validated reef-health labels exist only as tabular
acoustic indices (Lamont 2021), so we learn `audio → ecoacoustic indices +
sound-event detection → health`, and validate the index→health mapping against
that ground truth. End-to-end supervised `audio → health` is not honest with the
data on hand.

## Scientific framing (non-negotiable)
- **CoralSoundExplorer site labels (`naturel`/`passe`/`touriste`) are NOT health
  labels.** They are recording locations in the Bora Bora lagoon. Never report
  accuracy on them as "reef-health accuracy". `touriste→noisy` is a category
  error (anthropogenic noise is a confound, not a health level).
- **Lamont et al. 2021 (`datasets/dryad/`) is the validated ground truth**:
  Healthy/Degraded/Restored habitat labels + benthic cover % + fish surveys +
  per-recording acoustic metrics (SPL, ACI, phonic richness, fish-call types).

## Backbone strategy
- **SurfPerch** (local TF2 SavedModel, `surfperch-tensorflow2-1-v1/`) is the
  recommended reef-specific backbone, used **frozen** as an embedding extractor.
- It needs the `[tf]` extra (tensorflow + tensorflow_hub). The main venv is
  PyTorch-only; preferred pattern is to **export embeddings once from an isolated
  TF env** to `artifacts/embeddings/`, then train all heads in PyTorch/sklearn.
- PyTorch fallback backbone: **PANNs CNN14**.

## Steps (ranked)
1. ✅ **Scientific reframing** — adopt the index→health bridge. *(done: design)*
2. ✅ **Repo restructure + config system** — `reefhealth/` package, typed
   `Config`, retire duplicate code to `legacy/`. *(done)*
3. ✅ **Lamont ground-truth EDA** — KW tests, pairwise Mann-Whitney, Spearman
   vs coral cover, violin/heatmap/scatter figures. 10+ figures in
   `artifacts/figures/lamont_eda/`. ACI_HF most discriminative (KW p=0.003).
4. ✅ **Index → health model** — ACI/SPL/fish-call/phonic richness features;
   RF/GBM/SVM/LR with CalibratedClassifierCV; LOSO-CV; health score = ordinal
   expected value 0–100. Best: LR (balanced-acc ~0.58 LOSO, pessimistic lower
   bound due to confounded site design). Saved to
   `artifacts/checkpoints/index_health_logistic_regression.pkl`.
5. ✅ **SurfPerch embedding extractor** — single `.venv` (TF 2.21 + PyTorch
   cu130, Py3.13, uv-managed). Model inspected, `embed_segments_batched`
   tested. `scripts/export_surfperch_embeddings.py` available.
6. ✅ **Audio pipeline + inference** — `preprocessing/audio.py` (two-pass:
   native SR for ACI/SPL, 32 kHz for SurfPerch); `features/ecoacoustic_indices.py`
   (ACI + dBFS SPL); `features/surfperch_features.py` (reef logits → Lamont
   fish-call presence + phonic richness); `datasets/coral_sound_explorer.py`
   (recording manifest); `inference/pipeline.py` (ReefHealthPipeline end-to-end).
   Run: `python scripts/run_inference.py --per-site 3`
7. **Sound-event detection** — fish-call / snapping-shrimp / boat-noise detectors
   (SurfPerch `reef_label.csv` taxonomy) feeding ecological features.
8. **End-to-end inference** — hydrophone WAV → Reef Health Score, with
   uncertainty and per-segment explanations.
9. **Training infrastructure** (when deep heads land) — AMP, cosine schedule,
   early stopping, class-balanced loss, SpecAugment, TensorBoard/W&B,
   checkpointing, grouped CV, confusion matrices.

## Experiments / ablations to run
- Backbone comparison: SurfPerch vs PANNs vs raw indices (probe accuracy on
  reef taxonomy; index→health CV score).
- Which feature family drives health separation: classic indices vs fish-call
  presence vs deep embeddings.
- Score calibration: does the 0–100 score track coral cover % monotonically?
- Robustness: leave-one-site-out CV; lunar-phase / time-of-day confounds.

## Technical debt / risks
- Lamont workbook has **no raw audio** → cannot train audio→health end-to-end;
  index→health is the bridge. Revisit if audio is sourced.
- ReefSet audio absent (metadata only) → 35-class event detector deferred.
- TF/torch coexistence on Py3.13/Windows is fragile → isolate TF.
- Tiny labelled n (92) → strong regularisation + grouped CV mandatory; report
  confidence intervals, not point accuracy.
