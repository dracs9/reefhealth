# Marine AI — web platform

A web front end for this repo's reef-bioacoustics pipeline. Users sign up, upload hydrophone recordings, and
get a spectrogram, acoustic indicators, a sound-event profile and an **experimental** reef-condition
estimate. Recordings are grouped by site, with trends over time, PDF/CSV export and revocable public links.

Spec: [`docs/WEB_PLATFORM.md`](../docs/WEB_PLATFORM.md). All ten stages are implemented; see
[how it differs from the spec](#how-it-differs-from-the-spec-and-why).

- [Architecture](#architecture)
- [Run it locally](#run-it-locally)
- [Configuration](#configuration)
- [Tests and CI](#tests-and-ci)
- [Deployment](#deployment)
- [Security checklist](#security-checklist)
- [Troubleshooting](#troubleshooting)

## Architecture

```
browser ──► Next.js 14 (web/frontend)          pages, design system, charts
              │  /api/* rewrite (same origin, so auth cookies stay first-party)
              ▼
            FastAPI (web/backend/app)           auth, sites, uploads, analyses, exports, public links
              │        │             │
              │        │             └─► Postgres         users, sites, recordings, analyses, segments
              │        └─► Redis ──► Celery worker      runs one analysis at a time (--pool=solo)
              │                        │
              └────────► S3 storage ◄──┘                 uploads, spectrogram PNGs
                         (RustFS in compose; any S3)

browser ──► S3 directly: presigned POST for uploads (≤ 500 MB, size enforced by the policy),
            presigned GET for audio playback
```

The worker imports the research code directly. `app/ml/inference.py` is the only bridge:

| Model | Code | What the UI says |
|---|---|---|
| **Fast** | `reef_ai.health_model.assessor.HeuristicBackend` | "heuristic, not validated" |
| **Full** | `reefhealth.inference.pipeline.ReefHealthPipeline` (SurfPerch → ReefSet probe → health estimator) | sound events **validated (0.85)**, health score **experimental** |

File-level results are exactly what the core returns; `tests/test_inference.py` checks parity with
`ReefAssessor`. The Full model loads once per worker (`worker_init`, about 70 s cold).

```
web/
  backend/
    app/            main, settings, db models, auth, routers, storage, ml, reports (PDF), worker
    alembic/        migrations (0001 schema, 0002 domain_check)
    scripts/        seed, build_reference_ranges, build_example_snapshot, extract_logo_mark
    tests/          pytest (SQLite + local storage + inline analyses)
  frontend/
    app/            (marketing) landing/methodology · (auth) · app/* signed-in · r/[token] public
    components/     ui (design system) · report · sites · marketing
    e2e/            Playwright flow + screenshots at 1440 and 390 px
  docker-compose.yml  .env.example  dev.ps1  Makefile
```

## Run it locally

### Native on Windows (recommended for development)

Uses the repo's `.venv` (Python 3.13 with the TF/SurfPerch stack) plus the infrastructure in Docker.

```powershell
uv pip install -r web\backend\requirements.txt     # web deps on top of the research venv
copy web\.env.example web\.env
cd web\frontend; npm install; cd ..\..

.\web\dev.ps1 infra      # postgres :5433, redis :6379, S3 :9000 (console :9001), mailpit :8025
.\web\dev.ps1 migrate
.\web\dev.ps1 seed       # demo@example.org / reefdemo2026 — one site, five analyses
.\web\dev.ps1 dev        # API :8000 (/docs), worker, app :3000
```

Verification emails land in Mailpit at http://localhost:8025.

### Docker only

```bash
docker compose -f web/docker-compose.yml up --build
make -C web seed          # migrations run automatically when the backend starts
```

The images are CPU-only and have no TensorFlow, so only the Fast model is offered. To enable the Full model,
build with `WITH_SURFPERCH=1` (it applies to both the API and the worker, since the API reports availability)
and keep `surfperch-tensorflow2-1-v1/` and `artifacts/checkpoints/` in place. They are mounted read-only, as
is `datasets/seed_pool/` for the sample recording.

### PDF export on Windows

WeasyPrint needs Pango/GLib. The Docker image includes them. Natively on Windows, the PDF button explains
that they are missing (HTTP 503) until you install the GTK runtime:

```powershell
winget install MSYS2.MSYS2
C:\msys64\usr\bin\bash -lc "pacman -S --noconfirm mingw-w64-x86_64-pango"
$env:WEASYPRINT_DLL_DIRECTORIES = "C:\msys64\mingw64\bin"   # set before starting the API
```

### Regenerating derived assets

`.\web\dev.ps1 snapshot` rebuilds three things from real data:
- `app/ml/reference_ranges.json` (the "typical healthy range");
- the landing-page example (`frontend/public/example/`, a real analysis of a seed-pool file);
- the logo mark and favicons, from `assets/logo.png`.

## Configuration

Settings are read from the environment, then from `web/.env`. Every field lives in `backend/app/settings.py`
and is mirrored in `.env.example`.

| Variable | Default | Notes |
|---|---|---|
| `ENV` | `dev` | `test` disables rate limiting and Redis use. |
| `DATABASE_URL` | `postgresql+psycopg://marine:marine@localhost:5433/marine` | Any SQLAlchemy URL; tests use SQLite. |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and rate-limit storage. |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | CORS origin, S3 bucket CORS, email and share links. |
| `PUBLIC_API_BASE` | `http://localhost:8000` | Browser-reachable API URL; only used by local-disk storage. |
| `JWT_SECRET` | dev placeholder | **Set a long random value in production.** Also signs local-storage URLs. |
| `ACCESS_TOKEN_MINUTES` | `15` | Access-token lifetime (held in memory by the browser). |
| `REFRESH_TOKEN_DAYS` | `30` | Rotating httpOnly refresh cookie. |
| `UNVERIFIED_ANALYSIS_LIMIT` | `3` | Analyses allowed before the email is confirmed. |
| `AUTH_RATE_LIMIT` | `10/minute` | Per IP, on signup/login/reset/verify/password change. |
| `COOKIE_SECURE` | `false` | **`true` in production** (HTTPS only). |
| `REFRESH_COOKIE_PATH` | `/api/auth` | Path the browser sees through the Next.js rewrite. |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | empty / `1025` | Empty host prints emails to the API log. |
| `MAIL_FROM` | `Marine AI <no-reply@marine.local>` | |
| `STORAGE_BACKEND` | `s3` | `s3` or `local`. |
| `S3_ENDPOINT_URL` | `http://localhost:9000` | Endpoint the API and worker use. |
| `S3_PUBLIC_ENDPOINT_URL` | `http://localhost:9000` | Endpoint in browser-facing presigned URLs. It differs inside Docker. |
| `S3_BUCKET` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_REGION` | `marine-ai` / dev keys / `us-east-1` | The bucket and its CORS rule are created at API start. |
| `LOCAL_STORAGE_DIR` | `artifacts/web_storage` | For `STORAGE_BACKEND=local`. |
| `MAX_UPLOAD_BYTES` | `524288000` | 500 MB, enforced in the presigned policy and again by the worker. |
| `MIN_DURATION_S` | `5` | One analysis segment. |
| `HEALTH_ESTIMATOR_NAME` | `logistic_regression` | Checkpoint `artifacts/checkpoints/index_health_<name>.pkl`. |
| `DEMO_SAMPLE_PATH` | first seed-pool WAV | Powers "Try with a sample recording"; the button is hidden if the file is missing. |
| `TASK_ALWAYS_EAGER` | `false` | Run analyses inside the request (tests, `seed.py`). |
| `BACKEND_URL` (frontend) | `http://localhost:8000` | Target of the `/api/*` rewrite, **baked in at build time**. |
| `WITH_SURFPERCH` (compose build arg) | `0` | `1` installs TensorFlow so the Full model can run. |

## Tests and CI

```powershell
.\web\dev.ps1 test   # backend pytest · reef_ai suite · frontend tsc
.\web\dev.ps1 e2e    # Playwright against the running stack, both viewports
```

**Backend (pytest):**
- auth: rotation, revocation, the unverified limit;
- ownership: another user's data returns 404;
- upload validation: magic bytes, short audio;
- exact parity with `ReefAssessor`;
- per-model trends (Fast and Full are never mixed);
- CSV columns;
- PDF: a real PDF, or the explanatory 503 where Pango is missing;
- share links leak no coordinates, notes or owner;
- password change and account deletion.

The tests need no datasets: without `datasets/seed_pool` they use a labelled synthetic WAV and assert
structure only.

**Playwright:** landing, sign-up, upload, report, CSV/PDF, a share link opened logged out then revoked,
sites and trends, the Full-model report, and settings, checking for horizontal overflow at 1440 and 390 px.
Screenshots go to `frontend/e2e/__screenshots__/` (gitignored).

**CI** (`.github/workflows/web.yml`) runs backend pytest on Ubuntu with the same dependency files as the
Docker image (`requirements-core.txt` + `requirements.txt`), plus frontend `tsc`, lint and build. Playwright
and the Full model stay local, because they need the running stack and the model files.

## Deployment

**Frontend on Vercel.**
- Root directory `web/frontend`.
- Set `BACKEND_URL` to the public API URL **before building**; the rewrite is resolved at build time.
- The browser still only talks to the Vercel domain, so auth cookies stay first-party.

**Backend and worker** on Railway, Fly.io or a VPS, from `web/backend/Dockerfile` (build context: repo root):
- **API:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **Worker:** `celery -A app.worker.celery_app worker --pool=solo -l info`. Scale by adding workers.
- **Services:** managed Postgres, Redis and S3 (AWS S3, R2, B2 or similar). Set `S3_ENDPOINT_URL` and
  `S3_PUBLIC_ENDPOINT_URL` (usually the same outside Docker).
- **Production settings:** `FRONTEND_ORIGIN` = the Vercel URL, `COOKIE_SECURE=true`, a real `JWT_SECRET`, and
  SMTP credentials.
- **Full model:** build with `WITH_SURFPERCH=1`, and either bake `surfperch-tensorflow2-1-v1/` and
  `artifacts/checkpoints/` into the image or mount them as a volume. TensorFlow and SurfPerch add
  substantially to image size and worker memory, so check the worker's usage after the first Full analysis
  and size the instance from that.

## Security checklist

- [ ] `JWT_SECRET` is long and random, and is not the dev default.
- [ ] `COOKIE_SECURE=true`, everything served over HTTPS.
- [ ] `FRONTEND_ORIGIN` is the exact production origin (it drives CORS and the bucket's CORS rule).
- [ ] S3 credentials are scoped to the one bucket; the bucket is not public (all access is presigned).
- [ ] SMTP is configured, otherwise reset and verification links only appear in logs.
- [ ] Postgres backups are enabled; uploads are covered by the S3 provider's durability or versioning.

Built in: argon2 password hashes, rotating refresh tokens stored as hashes, rate limits on auth and public
endpoints, owner checks that answer 404, magic-byte and size validation, and public links that exclude
coordinates, notes and owner identity.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Frontend Docker build fails prerendering `/app` with "useAuth must be used inside AuthProvider" | The image's WORKDIR must not be `/app` (path collision with the `app/app` route). The Dockerfile uses `/src`; keep it. |
| `minio/minio` image not found | MinIO stopped publishing community images. Compose uses RustFS; any S3 store works. |
| Port 3000 still busy after stopping `npx next start` | npx leaves an orphaned node process. Start with `node node_modules/next/dist/bin/next start` or use `npm run dev`. |
| First Full analysis takes about a minute | The worker loads SurfPerch on start; later jobs take seconds. |
| PDF button says export isn't available | Pango is missing; see [PDF export on Windows](#pdf-export-on-windows). |
| Full model: every recording reads "Restored, 100%" with an orange warning | Expected. The health estimator was trained on calibrated dB re 1 µPa; uploads are uncalibrated dBFS, about 50 SD outside its training range, so it saturates. The report flags this from the estimator's own scaler. Fixing it needs a dBFS-trained or calibration-aware estimator. |
| Sign-in with `demo@marine.local` fails | `.local` is a reserved domain that email validation rejects. The demo user is `demo@example.org`. |

## How it differs from the spec, and why

| Spec | Implemented as | Why |
|---|---|---|
| `coral_sound_classifier.py`, healthy/degraded/noisy trained on French Polynesia | This repo's Fast/Full models; Degraded/Restored/Healthy | Those labels are CoralSoundExplorer site names, not health labels (CLAUDE.md rule 1). |
| "noisy" class | Boat-noise indicator (validated probe in Full, energy proxy in Fast) | Boat noise is a confound, not a level of reef health. |
| Caption "Trained on French Polynesian recordings" | An honest caption plus an out-of-domain warning | Matches what was actually trained and validated. |
| Trend lines `#1478B8 #22B5E3 #5B7385 #8E6BBF`; Restored/Degraded colours | Re-stepped palettes | The originals failed colour-vision and contrast checks (`styles/tokens.css` records the results). |
| Site averages and trends | Always per model | Fast and Full scores aren't comparable. |
| MinIO, RQ | RustFS, Celery | MinIO images are gone; RQ needs `fork`, which Windows lacks. |
| Google OAuth (optional) | Not implemented | Optional in the spec; email/password covers the flow. |
