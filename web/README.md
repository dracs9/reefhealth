# Marine AI — web platform

A web front end for the reef-bioacoustics pipeline in this repo: sign up, upload a hydrophone
recording, and get a spectrogram, acoustic indicators, a sound-event profile and an **experimental**
reef-condition estimate. Spec: [`docs/WEB_PLATFORM.md`](../docs/WEB_PLATFORM.md). This covers stages 1–6
(skeleton, design system, landing, auth, ML worker, upload and report). Sites/trends, exports, sharing
and settings are next.

```
web/
  backend/   FastAPI + SQLAlchemy/Alembic + Celery worker; imports reefhealth / reef_ai
  frontend/  Next.js 14 (App Router) + Tailwind + TanStack Query + Recharts
  docker-compose.yml   postgres · redis · S3 (RustFS) · mailpit · backend · worker · frontend
```

## How it differs from the spec, and why

The spec assumed a `coral_sound_classifier.py` with `healthy / degraded / noisy` classes trained on
French Polynesian recordings. Those labels are CoralSoundExplorer **site** names, not health labels
(CLAUDE.md, rule 1), so the platform uses this repo's own models instead:

| Model | What it is | Status shown in the UI |
|---|---|---|
| **Fast** | `reef_ai` `HeuristicBackend`: band levels → score | "heuristic, not validated" |
| **Full** | `ReefHealthPipeline`: SurfPerch → ReefSet probe → health estimator | sound events **validated (0.85)**, health score **experimental** |

- Classes are Degraded / Restored / Healthy. Boat noise is an indicator, not a class.
- File-level results are exactly what the core returns. `tests/test_inference.py` asserts parity with
  `ReefAssessor`.
- **Domain check (Full model).** The health estimator was fitted on Lamont 2021 levels in calibrated
  dB re 1 µPa (SPL_LF ≈ 137 dB). Uploaded audio gives uncalibrated dBFS (about −50 dBFS), roughly 50 SD
  away, so the logistic model saturates (P = 1.0). The report detects this from the estimator's own
  scaler and says the probabilities are not confidence. This is a limitation of the current health
  model, not of the web layer.
- Indicator levels are dBFS (uncalibrated). The "typical healthy range" comes from
  `scripts/build_reference_ranges.py` over the available `H.*` recordings (5 recordings, 2 plots) and
  is labelled indicative.
- MinIO no longer publishes community images, so compose uses RustFS (S3-compatible). The bucket and
  its CORS rule are created by the API on startup.
- Celery (not RQ) because it runs natively on Windows (`--pool=solo`).

## Run it

### Native (Windows, recommended for development)

```powershell
uv pip install -r web\backend\requirements.txt      # on top of the repo .venv
copy web\.env.example web\.env
cd web\frontend; npm install; cd ..\..
.\web\dev.ps1 infra      # postgres:5433, redis, S3:9000 (console 9001), mailpit:8025
.\web\dev.ps1 migrate
.\web\dev.ps1 seed       # demo@example.org / reefdemo2026
.\web\dev.ps1 dev        # API :8000, worker, app :3000
```

### Docker

```bash
docker compose -f web/docker-compose.yml up --build
make -C web migrate seed   # migrations also run on backend start
```

The backend image is CPU-only. To enable the Full model in docker, build the worker with TensorFlow
(`WITH_SURFPERCH=1`). `surfperch-tensorflow2-1-v1/`, `artifacts/checkpoints/` and `datasets/seed_pool/`
are mounted read-only. Without them, Full and the sample recording show as unavailable.

## Tests

```powershell
.\web\dev.ps1 test   # backend pytest (SQLite + local storage) · reef_ai suite · tsc
.\web\dev.ps1 e2e    # Playwright: landing → sign up → upload → report, screenshots at 1440 and 390 px
```

## Regenerating derived assets

`.\web\dev.ps1 snapshot` rebuilds `app/ml/reference_ranges.json`, the landing-page example
(`frontend/public/example/`, a real analysis of a seed-pool file) and the logo mark/favicons from
`assets/logo.png`.
