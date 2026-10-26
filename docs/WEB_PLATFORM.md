# Marine AI — Claude Code Prompt

> How to use: put this file in the root of an empty repository together with `coral_sound_classifier.py`, the trained models (`rf_model.joblib`, `rf_scaler.joblib`, `label_encoder.joblib`, `reef_cnn.pt`) and the logo (`logo.png`). Then tell Claude Code: "Read MARINE_AI_PROMPT.md and implement the platform stage by stage. Before each stage, show a short plan."

---

## 1. What we are building

**Marine AI** is a web platform for passive acoustic monitoring of coral reefs. Tagline: **Listen · Understand · Restore**.

Any user (researcher, dive center, student, NGO) signs up, uploads hydrophone recordings and gets:

1. **Spectrogram** — a Mel spectrogram of the recording with time and frequency axes.
2. **Acoustic Indicators** — ACI, spectral entropy, spectral centroid, RMS, HF energy ratio (2–20 kHz), LF noise (<500 Hz), and energy per frequency band.
3. **Reef Condition Estimate** — class `healthy / degraded / noisy`, class probabilities, a Health Score from 0 to 100, and a breakdown by 5-second segment.
4. **Monitoring Trends** — how the Health Score and indicators change over time at each monitoring site.

The ML part is already done in `coral_sound_classifier.py`. **Do not rewrite it**; import it: `load_and_segment`, `extract_features`, `extract_mel_image`, `compute_health_score`, `acoustic_complexity_index`, `low_freq_noise`, `spectral_entropy`, `high_freq_energy_ratio`, `predict_file`. If the web app needs changes (for example, returning per-segment results), write a thin wrapper in `backend/app/ml/inference.py`.

---

## 2. Stack

**Frontend**
- Next.js 14 (App Router) + TypeScript
- Tailwind CSS. Build components yourself or use headless primitives (Radix). Do not use ready-made "AI dashboard" themes
- Recharts for trends and bar charts
- Spectrogram: the backend returns a PNG (rendered with matplotlib, colormap below) plus axis metadata. The frontend draws the axes and labels on top
- react-dropzone for uploads
- TanStack Query for requests and job-status polling

**Backend**
- FastAPI (Python 3.11), Pydantic v2
- PostgreSQL + SQLAlchemy 2 + Alembic
- Redis + RQ (or Celery) for background analysis: files can be hundreds of MB, and analysis must not block the request
- File storage: S3-compatible (MinIO in docker-compose), with local disk as a fallback
- Auth: email + password (argon2), JWT access token (15 min) + refresh token in an httpOnly cookie. Google OAuth optional
- librosa, numpy, scikit-learn, torch (CPU), soundfile, matplotlib

**Infrastructure**
- `docker-compose.yml`: frontend, backend, worker, postgres, redis, minio
- `.env.example` with every variable
- `Makefile` or npm scripts: `dev`, `migrate`, `seed`, `test`

---

## 3. Design system

### Mood
Minimal, light, calm and scientific. References: oceanographic institute websites, Linear, Stripe Docs, Notion. The platform should look like a researcher's tool, not an "AI product".

### What NOT to do (important)
- No dark backgrounds with neon glow, no glow effects, no glassmorphism, no blurred overlays
- No purple-to-teal gradients, "star dust", animated grids or particles
- No buzzwords in copy: "revolutionary", "AI-powered magic", "unleash", "next-gen"
- No emoji in the UI
- At most one shadow per card; by default cards use a 1px border and no shadow
- Icons are line icons only, one stroke weight (Lucide, stroke 1.5)

### Palette (CSS variables)
```css
--bg:            #FFFFFF;
--bg-subtle:     #F5F9FC;   /* section and sidebar background */
--bg-tint:       #EAF4FA;   /* highlighted blocks, hover */
--border:        #DCE8F0;
--border-strong: #C3D6E3;
--text:          #0E2433;   /* primary text, dark navy, not black */
--text-muted:    #5B7385;
--text-faint:    #8CA0AE;

--primary:       #1478B8;   /* buttons, links */
--primary-hover: #0F6399;
--primary-soft:  #E1F0F9;
--brand-cyan:    #22B5E3;   /* logo color, accents and charts only */

--healthy:       #2E9E6A;   --healthy-soft:  #E5F5EC;
--degraded:      #C98A12;   --degraded-soft: #FBF2DE;
--noisy:         #D0544B;   --noisy-soft:    #FBE9E7;
```
No dark theme in the first version, but define every color through variables so one can be added later.

### Typography
- Headings and UI: **Inter** (or Manrope), weights 400/500/600. No 800–900
- Numbers and technical values (Hz, dB, ACI): **JetBrains Mono** with `font-variant-numeric: tabular-nums`
- Scale: 12 / 14 / 16 / 20 / 28 / 40 px. The landing hero heading is at most 48 px
- Body text 15–16 px, line height 1.6, line length up to 68 characters

### Shape and rhythm
- Radii: 8 px (inputs, buttons), 12 px (cards)
- Spacing in multiples of 4; 96–128 px between landing sections
- Buttons: primary (`--primary` fill, white text), secondary (white with a `--border-strong` border), ghost (text only)
- Motion is functional only: 150–200 ms ease-out on hover and focus, a gentle fade-in for results. No parallax, no infinite animations
- Visible focus states (2px `--primary` outline), WCAG AA contrast

### Logo
`logo.png` is a cyan mark on a dark navy background. For the light UI:
1. Cut out the mark (wave, corals, fish, sound wave) onto a transparent background and save it as SVG or PNG
2. In the header, use the mark at 28–32 px next to the word "Marine AI" in Inter 600, color `--text`
3. On white, color the mark `--primary` (#1478B8), because the original cyan is hard to read on white
4. The original logo on its dark background may be used once: in the footer or in the "About" block on the landing page
5. Make the favicon from the mark

### Data colors
- Spectrogram colormap: light and sequential, from white through light blue to dark navy (for example matplotlib `Blues`, or a custom `#FFFFFF → #BFE3F5 → #22B5E3 → #0B3A5C`). Not `viridis`/`magma` on black
- Trend lines per site: `--primary`, `--brand-cyan`, `#5B7385`, `#8E6BBF`
- Always show reef condition with both a color **and** a text label

---

## 4. Pages

### 4.1 Landing page `/` (for new users)
A calm one-page structure:
1. **Header**: logo, links (How it works · Indicators · For researchers), on the right "Sign in" (ghost) and "Get started" (primary). Sticky, white, 1px bottom border
2. **Hero**: heading "Listen to the reef." and a one-sentence subheading saying the platform estimates reef condition from hydrophone recordings. Two buttons: "Analyze a recording" and "See example report". On the right (below on mobile), a **real report snippet**: a small spectrogram, a "Healthy · 82/100" badge and three indicators. Not an abstract illustration
3. **How it works**: three steps in a row with line icons: Upload (WAV/FLAC from a hydrophone) → Analyze (5-second segments, 302 acoustic features, model) → Monitor (trends per site)
4. **What you get**: four cards — Spectrogram, Acoustic Indicators, Reef Condition Estimate, Monitoring Trends. Each has a small preview and 1–2 lines of text
5. **The science**: a short block explaining that a healthy reef sounds complex (snapping shrimp, fish calls in 2–20 kHz) while a degraded reef is quieter and poorer. The Health Score formula in a monospace font. A link to the Methodology page
6. **Recording guidelines**: sample rate ≥ 44.1 kHz, duration ≥ 1 min, hydrophone 1–2 m above the seabed, record away from engine noise
7. **CTA** on a light blue `--bg-tint` background: "Start monitoring your reef", button "Create free account"
8. **Footer**: logo, links (Methodology, Privacy, Contact), "Built on the CoralSoundExplorer dataset"

### 4.2 Authentication
- `/signup`: name, email, password (with a strength indicator), optional organization, consent checkbox. A "Continue with Google" button if OAuth is configured
- `/login`: email, password, "Forgot password?"
- `/forgot-password`, `/reset-password/[token]`: reset by email. In dev, emails go to the console or to Mailpit
- `/verify-email/[token]`: email confirmation; unverified users can run at most 3 analyses
- Auth layout: a centered 400 px card on `--bg-subtle`, logo on top. On desktop, the left side may show a calm spectrogram or a reef photo with a caption. No gradients
- Validation errors appear inline under the fields
- Protected routes via Next.js middleware; silent refresh when the access token expires

### 4.3 The app (after sign-in)
Layout: a narrow sidebar on the left (`--bg-subtle`, 232 px; collapses into bottom navigation on mobile), a top header with search and the user menu.

- **`/app` — Overview**: recent analyses (table), average Health Score per site, a prominent "New analysis" button. Empty state for new users: a short guide and a "Try with a sample recording" button (runs analysis on a built-in demo file)
- **`/app/upload` — New analysis**:
  - Dropzone listing accepted formats (.wav, .flac, .aiff, .mp3; up to 500 MB)
  - Recording metadata: site (pick an existing one or create a new one with a name and coordinates), recording date and time, depth (m), hydrophone model, notes
  - Model choice: Random Forest (fast) / CNN (more accurate)
  - Upload directly to S3 via a presigned URL with a progress bar, then create the analysis job
- **`/app/analyses/[id]` — Report** (the main screen):
  - Header: file name, site, date, duration, sample rate, status
  - While the job runs: steps "Uploaded → Segmenting → Extracting features → Classifying → Done" with status polling
  - **Reef Condition Estimate**: a large Health Score (number and semicircular gauge), a class badge, the three class probabilities as horizontal bars, a confidence line. Always show this caption below: "Experimental estimate. Trained on French Polynesian reef recordings; accuracy may be lower for other regions."
  - **Spectrogram**: full-width image with Time (s) and Frequency (kHz) axes. Time zoom (range selection). An audio player synced with a cursor on the spectrogram
  - **Segment timeline**: a strip of 5-second segments colored by class. Clicking a segment shows its probabilities and indicators
  - **Acoustic Indicators**: a table or grid with value, unit, a short explanation (tooltip), and comparison with the typical healthy-reef range
  - **Frequency bands**: a bar chart of energy per band (20–100 Hz, 100–500 Hz, 0.5–2 kHz, 2–5 kHz, 5–10 kHz, 10–20 kHz) in dB
  - Actions: Export PDF (rendered on the backend with WeasyPrint), Export CSV (per-segment data), Share (revocable read-only public link), Delete
- **`/app/sites` and `/app/sites/[id]` — Monitoring Trends**:
  - Site list: name, number of recordings, latest Health Score, a small sparkline
  - Site page: Health Score line chart over time (ranges 7d / 30d / 90d / All), an indicator switcher (ACI, HF ratio, LF noise, Entropy), class distribution by month (stacked bar), a table of all recordings. If coordinates exist, a small map (Leaflet + OpenStreetMap)
  - Compare several sites on one chart
- **`/app/settings`**: profile, change password, organization, delete account, API key (for later)
- **`/methodology`** (public): features, Health Score formula, model architecture, limitations, dataset and references

---

## 5. Backend API

```
POST   /auth/signup | /auth/login | /auth/refresh | /auth/logout
POST   /auth/forgot-password | /auth/reset-password | /auth/verify-email
GET    /me

GET    /sites                     POST /sites
GET    /sites/{id}                PATCH/DELETE /sites/{id}
GET    /sites/{id}/trends?metric=health_score&from=&to=

POST   /uploads/presign           -> { upload_url, object_key }
POST   /analyses                  -> { id, status: "queued" }   (object_key, site_id, metadata, model)
GET    /analyses?site_id=&page=
GET    /analyses/{id}             -> status + results
GET    /analyses/{id}/spectrogram.png
GET    /analyses/{id}/segments.csv
GET    /analyses/{id}/report.pdf
POST   /analyses/{id}/share       DELETE /analyses/{id}/share
GET    /public/reports/{token}
DELETE /analyses/{id}
```

### Data models (minimum)
- `User`: id, email, password_hash, name, organization, email_verified, created_at
- `Site`: id, owner_id, name, lat, lon, description
- `Recording`: id, owner_id, site_id, object_key, filename, duration_s, sample_rate, recorded_at, depth_m, hydrophone, notes
- `Analysis`: id, recording_id, model (`rf`/`cnn`), status (`queued`/`processing`/`done`/`failed`), error, predicted_class, probabilities (JSONB), health_score, indicators (JSONB), band_energy (JSONB), spectrogram_key, share_token, created_at, finished_at
- `Segment`: id, analysis_id, index, start_s, predicted_class, probabilities (JSONB), health_score, indicators (JSONB)

### Analysis job (worker)
1. Download the file from S3, validate format and duration (reject if shorter than 5 s)
2. `load_and_segment` → 5-second segments, resampled to 44.1 kHz, normalized
3. For each segment: features, prediction, health score, indicators
4. File-level aggregation: class from the mean of probabilities, median health score, mean indicators
5. Spectrogram of the whole recording (downsample in time for recordings longer than 10 min), PNG to S3
6. Save the results and update the status. Store errors in `error` and show them as readable text
7. Load the models once when the worker starts, not per job

### Security and limits
- Check MIME type and magic bytes, 500 MB size limit
- Rate limiting on auth endpoints
- Users see only their own sites and analyses (check owner_id on every request)
- CORS restricted to the frontend domain

---

## 6. Work order (stages)

1. **Skeleton**: monorepo `frontend/` + `backend/`, docker-compose, database, migrations, health-check endpoint
2. **Design system**: tokens, fonts, base components (Button, Input, Card, Badge, Table, Tabs, EmptyState, Skeleton). A `/dev/ui` page to preview components
3. **Landing page**
4. **Authentication** (backend + pages)
5. **ML wrapper and worker**: run it on 2–3 files from CoralSoundExplorer and check the results match `coral_sound_classifier.py`
6. **Upload and analysis report**
7. **Sites and Monitoring Trends**
8. **Exports (PDF/CSV), public links, settings**
9. **Tests**: pytest for the API and inference, Playwright for the "sign up → upload → report" flow
10. **README**: local setup, environment variables, deployment (frontend on Vercel, backend and worker on Railway/Fly.io/a VPS)

After each stage, run the project, check that everything works, and take Playwright screenshots of the key pages at 1440 px and 390 px wide to verify the layout.

---

## 7. Definition of done

- A new user goes from the landing page to sign-up, uploads a WAV and sees the full report in under 2 minutes (for a 1-minute recording)
- All four blocks (Spectrogram, Indicators, Condition Estimate, Trends) work on real data, not mocks
- The UI is light and minimal, with nothing from the "What NOT to do" list
- The layout holds up at 390 px
- `docker compose up` starts everything from scratch, and `make seed` creates a demo user with one site and several analyses