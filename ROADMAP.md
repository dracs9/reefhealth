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
3. **Lamont ground-truth EDA** — distributions of indices by habitat; which
   indices separate Healthy/Degraded/Restored; correlation with coral cover.
4. **Index → health model** — ecoacoustic index implementations
   (`features/ecoacoustic_indices.py`) + classifier/regressor with
   **site-grouped CV** (n≈92). Deliver Reef Health Score (0–100) + class.
5. ✅ **SurfPerch embedding extractor** — `.venv-tf` (TF 2.21 / Py3.11), model
   inspected (input: (B,160000)@32kHz; embedding: (B,1280); reef_label: (B,38)).
   `scripts/export_surfperch_embeddings.py` tested end-to-end. Embeddings cached
   to `artifacts/embeddings/surfperch_embeddings.npz`. Run full export:
   `.venv-tf/Scripts/python.exe scripts/export_surfperch_embeddings.py`
6. **Audio pipeline** — CSE recording index, loader, segmentation, normalisation;
   compute indices + embeddings over field audio → feed the health model.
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
