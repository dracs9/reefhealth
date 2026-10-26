# Reef Bioacoustics — Coral-Reef Health & Acoustic Restoration

Estimate **coral-reef ecological health from underwater audio**, and drive an
**autonomous acoustic-restoration** loop from that estimate. This is *not* a
sound classifier — it turns hydrophone recordings into (a) validated reef
sound-event detections and (b) an honest reef-health assessment
(Healthy / Degraded / Restored) with confidence intervals.

```
hydrophone WAV
  → preprocessing (load, resample 32 kHz, 5 s segments)
  → SurfPerch embeddings (frozen deep CNN, 1280-d)
  → ReefSet probe → sound events + soundscape profile     [detector: 0.85 bal-acc]
  → health model (trained on labeled reef audio)          [0.79 cross-site, AUC 0.89]
  → Reef Health output + honest confidence intervals
```

The project is deliberately built around **scientific honesty**: small-*n* data,
site/health confounds, and confidence intervals are handled explicitly rather
than hidden behind an inflated accuracy number.

---

## The layers

| Layer | Package | What it is |
|-------|---------|------------|
| **Science core** | `reefhealth/` | The validated models: SurfPerch backbone, ReefSet sound-event detector, and the reef-health probe. Frozen, reproducible, defensible. |
| **Platform** | `reef_ai/` | An orchestration layer that wraps the core into an autonomous *acoustic-restoration station*: capture → assess health → decide → play healthy-reef soundscapes → measure the response. Simulation-first (mock hardware serving real audio), with a FastAPI service and a pluggable speaker driver. |
| **Web platform** | `web/` | *Marine AI*: a multi-user web app (FastAPI + Next.js) for uploading hydrophone recordings and reading the results: spectrogram, indicators, sound-event profile, experimental condition estimate, site trends, PDF/CSV export and share links. See [`web/README.md`](web/README.md). |

The platform reports **acoustic observations only** — it never claims that
playing sound "restored" a reef. Volume/duration are safety-clamped, and a share
of cycles run silent as controls.

---

## Results (honest, current)

| Task | Metric | Notes |
|------|--------|-------|
| Sound-event detection | **0.85** balanced acc, 0.98 top-5 | Validated on ReefSet ground truth |
| Health, cross-site (new reef) | **0.79** bal-acc, **AUC 0.89** [0.87–0.90] | Train Bontosua → test Badi + Salisi |
| Health, reef-level | **AUC 0.96** [0.84–1.00] | Deployment unit; wide CI (only 15 reefs) |
| Health, within-site | **0.92** | Same reef, different plots |
| Health baseline (start) | 0.43 | 91 hand-computed acoustic indices |
| Random CV (LEAKY — never report) | 0.99 | Illustrates data leakage only |

**The core finding:** to learn *health* rather than *site identity*, train on a
site that has BOTH healthy and degraded plots (Bontosua). The confound is broken
in the training data, not by a fancier model. Always evaluate with **site-grouped
CV**, never a random split (random CV leaks recording identity → a 0.99 lie).

---

## Setup

Single [`uv`](https://docs.astral.sh/uv/)-managed virtual environment at `.venv`
(Python 3.13, Windows). It contains **both** PyTorch (CUDA cu130) and
TensorFlow 2.21 (for the SurfPerch backbone).

```powershell
# Create/sync the environment from pyproject.toml + uv.lock
uv sync

# Run Python (there is no pip/activate in Scripts):
.\.venv\Scripts\python.exe <script>

# Install an extra package:
uv pip install <pkg> --python .\.venv\Scripts\python.exe
```

> **Do NOT run bare `uv run`** — it can re-resolve torch to the CPU build and
> break CUDA. Always call the interpreter directly as shown above.

---

## Quick start

### 1. The health model (headline 0.79 cross-site result, ~10 s)
```powershell
.\.venv\Scripts\python.exe scripts\train_health_williams.py
```
Prints the three honest evaluations (mixed-site train = winner, confounded train,
within-site LORO) and the leaky random-CV reference, and saves the deployable
model to `artifacts/checkpoints/williams_health_indo_pretrained.pkl`.

### 2. Defense-grade numbers (threshold calibration + bootstrap 95% CIs)
```powershell
.\.venv\Scripts\python.exe scripts\calibrate_and_ci.py
```

### 3. Sound-event detector (trains the ReefSet probe → 0.85; slow first run)
```powershell
.\.venv\Scripts\python.exe scripts\train_reefset_probe.py --reuse-cache
```

### 4. End-to-end inference on field audio (Bora Bora / CoralSoundExplorer)
```powershell
.\.venv\Scripts\python.exe scripts\run_inference.py --per-site 4
```

---

## The restoration platform (`reef_ai`)

An autonomous station that runs experiment cycles: capture baseline audio →
assess reef health → decide whether to broadcast a healthy-reef soundscape →
play it → capture post audio → report the measured acoustic change. It runs fully
in **simulation** on a dev machine (`MockHydrophone` serves *real* labeled reef
WAVs, so the assessment sees genuine audio).

### Run experiment cycles
```powershell
# One cycle, fast TF-free heuristic assessor
.\.venv\Scripts\python.exe scripts\run_station_cycle.py

# Several cycles with the validated pipeline assessor (loads SurfPerch)
.\.venv\Scripts\python.exe scripts\run_station_cycle.py --cycles 3 --backend pipeline
```

### 🔊 Hear it through your laptop speakers
By default the speaker is a silent mock (it only logs what it *would* play).
Pass `--speaker laptop` to broadcast the chosen soundscape audibly through your
computer's default output device (via `sounddevice`):

```powershell
# Emit playback through the laptop speakers as cycles run
.\.venv\Scripts\python.exe scripts\run_station_cycle.py --cycles 5 --speaker laptop

# Wait for each playback to finish before continuing
.\.venv\Scripts\python.exe scripts\run_station_cycle.py --speaker laptop --speaker-blocking
```

The `LaptopSpeaker` driver loops short reef clips to fill the playback window,
applies the safety-clamped volume, and is non-blocking by default so the station
loop is never stalled. On a headless machine with no audio backend it falls back
to the silent mock automatically. (Audible playback lets you *listen to what the
platform would broadcast* — it is not a biological result.)

### REST API
```powershell
.\.venv\Scripts\python.exe -m uvicorn reef_ai.api.app:app --reload
```
Interactive docs at <http://127.0.0.1:8000/docs>. Endpoints cover the station
lifecycle: `/status`, `/recordings/*`, `/health/estimate`, `/playback/*`,
`/sounds`, and `/experiments/*`.

---

## The web platform (`web/`)

*Marine AI* puts both models behind a web app. **Fast** is the `reef_ai` heuristic, labelled not validated.
**Full** is `ReefHealthPipeline`: validated sound events plus an experimental health score.

```powershell
.\web\dev.ps1 infra; .\web\dev.ps1 migrate; .\web\dev.ps1 seed; .\web\dev.ps1 dev
```

One finding surfaced while building it. The Full pipeline's health estimator was fitted on Lamont's
calibrated SPL (dB re 1 µPa), but uploaded audio yields uncalibrated dBFS, roughly 50 SD outside its
training range. On such uploads it saturates to "Restored, 100%". The web report detects this and warns
instead of presenting it as confidence. Setup, configuration, deployment and the full list of deviations
from the spec are in [`web/README.md`](web/README.md).

---

## Datasets (all local under `datasets/` and the repo root)

| Dataset | Path | Role |
|---------|------|------|
| **Williams Indonesia** | `datasets/outputs/outputs/precomputed_features/` | 3,336 recordings, 128-d CNN embeddings, H/D labels in filenames. **Primary health data.** |
| **ReefSet** | `ReefSet_v1.0/dataset/` | 57,074 labeled sound-event clips (~1.88 s, 16 kHz). Trains the detector. |
| **Lamont 2021** | `datasets/dryad/*.xlsx` | 91 rows of validated acoustic indices + health labels (no audio). |
| **CoralSoundExplorer** | `datasets/CoralSoundExplorer/audio/audio/` | 1,305 Bora Bora WAVs — **site labels only, NOT health**. |
| **Tutorial sample** | `datasets/tutorial_sample_data/` | 262 labeled Indonesian WAVs (H/D/R, raw audio) for end-to-end tests. |

> **CoralSoundExplorer folder names (`naturel` / `passe` / `touriste`) are
> RECORDING SITES, not health labels.** Never report accuracy on them as
> "reef-health accuracy". Health on Bora Bora is *not* validated — report
> soundscape descriptors there, not a health score.

---

## Layout

```
reefhealth/            science core (installable package)
  datasets/            williams_reef · reefset · lamont2021 · coral_sound_explorer
  preprocessing/       audio I/O, segmentation, centre-padding
  features/            ecoacoustic indices, feature engineering
  models/              reefset_probe · backbones/surfperch (frozen extractor)
  health/              index → health classifiers (LR/RF/XGBoost/SVM/MLP)
  evaluation/          grouped CV, ReefSet validation
  inference/           end-to-end ReefHealthPipeline
reef_ai/               restoration platform
  station.py           composition root (wires the whole station)
  config.py            typed, YAML-overridable platform config
  hardware/            device interfaces + mock + LaptopSpeaker driver
  playback/            sound library + safety-capped playback controller
  decision_engine/     rule-based policy (when/whether to play)
  experiments/         cycle runner + observation-only reports
  health_model/        assessor wrapping the reefhealth core
  db/  api/  monitoring/  scheduler/  telemetry/
scripts/               entry points (train_*, calibrate_and_ci, run_station_cycle, ...)
datasets/              raw data + precomputed embeddings
artifacts/             checkpoints, figures, embeddings, sound_library, DB (gitignored)
CLAUDE.md              guidance + non-negotiable scientific rules — read this first
```

---

## Tests

```powershell
# Fast suite (TF/SurfPerch tests are deselected by default)
.\.venv\Scripts\python.exe -m pytest tests -q

# Include the slow tests that load SurfPerch
.\.venv\Scripts\python.exe -m pytest tests -q -m slow

# Hardware-driver conformance suite — run ON the station, with devices attached
python -m pytest tests/reef_ai -q -m hardware
```

## Running on a Raspberry Pi

**[`docs/RASPBERRY_PI_4.md`](docs/RASPBERRY_PI_4.md)** — blank Pi 4 to a verified
station: what to copy (a `git clone` gets you code only), pinned dependencies,
I²S/1-Wire overlays and wiring, the selftest, the hardware conformance suite, and
the SQL that proves a cycle was real. `configs/station_pi4.yaml` is the matching
profile.

What is and is not ready for a field deployment: [`docs/HARDWARE_READINESS.md`](docs/HARDWARE_READINESS.md).
Turning device-relative dBFS into real sound pressure: [`docs/CALIBRATION.md`](docs/CALIBRATION.md).

## Lint and type checking

Both are expected to report zero. Pylance settings live in `pyrightconfig.json`,
so the editor and the command line agree.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
npx --yes pyright@latest          # same engine Pylance runs in VS Code
```

**Pylance sees more than the pyright CLI.** The VS Code extension bundles its own
stubs for `pandas`, `matplotlib` and `sklearn`; the CLI uses whatever those
packages ship inline. The two disagree, so code can be clean in one and not the
other. The tree is kept clean under **both**. To reproduce the editor's view
from a shell:

```powershell
# point pyright at Pylance's bundled stubs (adjust the version in the path)
$stubs = (Get-ChildItem "$env:USERPROFILE\.vscode\extensions\ms-python.vscode-pylance-*\dist\bundled\stubs" | Select-Object -Last 1).FullName
(Get-Content pyrightconfig.json) -replace '^\s*//.*$','' | ConvertFrom-Json |
  Add-Member -NotePropertyName stubPath -NotePropertyValue $stubs -PassThru |
  ConvertTo-Json | Set-Content pyrightconfig.pylance-repro.json
npx --yes pyright@latest -p pyrightconfig.pylance-repro.json
```

Also note Pylance defaults to `openFilesOnly`, so its Problems panel shows only
the files you have open — the commands above check the whole workspace.

Scattered `# pyright: ignore[...]` comments mark places where a third-party stub
is wrong rather than the code — chiefly pandas (`iterrows`/`groupby` scalars
typed as a union of every possible dtype), scikit-learn (`zero_division=0`
mistyped as `str`), and `gpiozero`, which is Pi-only and absent on a dev machine
by design. Most exist for the CLI's inline types and are redundant under
Pylance's stubs (and vice versa) — that asymmetry is why both must be run.
Prefer a narrow per-line ignore with a reason over widening the config, and
prefer an explicit `str()`/`float()` coercion over an ignore where the value
genuinely is a path or a number.

---

## Reference

Williams et al. (2025), *"Unlocking the soundscape of coral reefs with artificial
intelligence: pretrained networks and unsupervised learning win out"*, PLOS
Computational Biology (PMC12064026).
Data: Zenodo [10.5281/zenodo.14841479](https://doi.org/10.5281/zenodo.14841479).
