# Hardware Readiness — software gaps

What must change in the software before the `reef_ai` station can run on a real
physical device (hydrophone + underwater transducer + sensors on an embedded
board) instead of in simulation.

Status of the codebase today: the orchestration layer is complete and honest,
but **every hardware driver except the laptop speaker is a mock**, and several
design choices are only correct *because* nothing real is attached. The items
below are ordered by whether they block a first in-water deployment.

Legend: **P0** = blocks any hardware run · **P1** = blocks a trustworthy /
unattended deployment · **P2** = quality, do before a long field campaign.

---

## 1. Missing drivers (P0)

`reef_ai/hardware/` contains `MockHydrophone`, `MockSensorArray`, `MockSpeaker`
and one real driver, `LaptopSpeaker` (host audio out only). Three real drivers
must be written against the existing `Protocol`s in
`reef_ai/hardware/interfaces.py`.

### 1.1 `Hydrophone` — real capture
`MockHydrophone.capture()` (`reef_ai/hardware/mock.py:42`) ignores both its
`seconds` and `sample_rate` arguments and just returns the next pre-existing WAV
from a pool directory. A real driver needs to:

- open an input stream on a named/indexed capture device and actually record
  `seconds` at `sample_rate`;
- write the WAV to a configurable capture directory and return its path;
- apply and record the preamp **gain** setting;
- detect and flag clipping and dropped frames (an over-driven capture silently
  corrupts every downstream acoustic index);
- fail loudly on device-not-present rather than returning a stale file.

### 1.2 `Speaker` — real transducer output
`LaptopSpeaker` (`reef_ai/hardware/local_speaker.py`) is the right shape but
targets the host default output. For an amplified underwater projector:

- select the output device explicitly (config, not system default);
- drive an **amplifier enable / mute line** (GPIO) around playback, so the amp
  is powered down between sessions and hard-muted on fault;
- map `volume` to a *calibrated* level, not a bare linear gain (see §3).

### 1.3 `SensorArray` — real sensors
`MockSensorArray` (`reef_ai/hardware/mock.py:97`) produces seeded synthetic
temperature/depth/GPS/battery. Real driver: I²C/serial temperature + pressure
(→ depth), GPS (surface fix only), and a battery-voltage ADC. Every field is
already `Optional`, so a partial sensor set is representable — return `None`
rather than a plausible-looking fake.

### 1.4 Driver selection is not wired into config
`PlatformConfig` (`reef_ai/config.py:67`) has only `speaker_backend`. There is
no way to choose a hydrophone or sensor driver, a device index, a sample rate
per device, or a gain. `build_station()` hardcodes
`hardware_profile="mock"` in the deployment row (`reef_ai/station.py:54`), so
the database will label real field data as mock.

**To do:** add a `hardware` config block (per-device backend + device id + gain
+ calibration), a small driver registry, and pass the real profile string
through to `get_or_create_deployment`.

---

## 2. The experiment loop has a real-hardware correctness bug (P0)

`ExperimentRunner.run_cycle()` calls `controller.play(...)` and then immediately
starts the post-playback capture (`reef_ai/experiments/runner.py:127-144`).
Both `MockSpeaker.play` and `LaptopSpeaker.play` are **non-blocking** by
design — they return at once and report a *predicted* `ended_at`.

In simulation this is harmless (nothing is emitted). On hardware the "post"
recording would start while the projector is still playing, so the station
would record its own stimulus and score it as a reef response. This invalidates
the entire before/after design.

**To do:**
- add an explicit wait for playback completion (either `blocking=True` for
  field use, or an `is_playing()` / `wait()` method on the `Speaker` protocol);
- add a configurable **settle delay** between playback end and post capture;
- have `PlaybackHandle.ended_at` reflect the *measured* end time, and persist
  the discrepancy when it differs from the requested duration.

Related: `POST /recordings/stop` (`reef_ai/api/app.py:77`) is a no-op stub, and
`Recorder` documents a `continuous` mode that no driver implements. Either
implement a rolling-buffer capture mode or remove the mode from the API surface
so the field operator is not misled.

---

## 3. Calibration: the numbers are currently device-relative (P0/P1)

Acoustic indices are computed from raw digital samples
(`reefhealth/features/ecoacoustic_indices.py`, used by
`HeuristicBackend.assess`), so "SPL" is really dBFS — no hydrophone sensitivity
or preamp gain is applied anywhere in the repo.

Consequences on hardware:
- `boat_noise_fraction` is a band-power ratio, so it survives a gain change —
  but the decision threshold `boat_noise_max = 0.35`
  (`reef_ai/config.py:43`) was never tuned against a real hydrophone's
  frequency response and will need re-tuning per device.
- Absolute levels are not comparable across devices, sites, or deployments.
- Playback `volume` is a unitless 0–1 gain with no relation to emitted sound
  pressure, so the safety caps in `PlaybackCaps` **do not actually cap acoustic
  output** — they cap a digital gain.

**To do:**
- store hydrophone sensitivity (dB re 1 V/µPa) + preamp gain in config, apply
  them so SPL is reported in dB re 1 µPa, and persist the calibration constants
  **on the recording row** so old data stays interpretable after a hardware
  change;
- calibrate the projector: measure emitted SPL at 1 m for a reference file at a
  known gain, and express the playback cap as a max SPL that the controller
  converts to a digital gain;
- re-tune `DecisionThresholds` against real captures before trusting them.

---

## 4. Safety and power (P1)

The station drives a sound source at live animals, unattended, on a battery.

- **No battery awareness.** `battery_v` is read, stored in the `environment`
  table, and then never used. `DecisionContext`
  (`reef_ai/decision_engine/base.py`) has no battery field, so the policy
  cannot refuse the highest-draw action (playback) on a dying battery.
  → add `battery_v` to `DecisionContext` and a low-voltage cutoff rule in
  `RuleBasedPolicy.decide`, ahead of the cooldown check.
- **No daily duty-cycle limit.** `cooldown_s` spaces playbacks but nothing caps
  total emission per day. Add a per-day playback budget (seconds) enforced in
  the policy from the `playback_sessions` table.
- **No watchdog / fail-safe mute.** If the process crashes mid-playback the amp
  keeps driving. Need a hardware watchdog or an amp-enable line that
  de-asserts on process exit, plus a mute-on-startup step.
- **No thermal / over-current hook** on the amplifier.
- `/playback/stop` exists and is the right emergency-stop primitive — keep it,
  and make sure it is reachable without the full station being healthy.

---

## 5. Compute stack will not install on an embedded board (P1)

`pyproject.toml` pins `torch==2.10.0+cu130` / `torchvision` / `torchaudio` from
the CUDA 13.0 Windows index, and restricts resolution to
`sys_platform == 'win32' and platform_machine == 'AMD64'`
(`pyproject.toml:67-80`). The lock cannot resolve on aarch64 Linux at all.

Also note **torch is not used by the inference path** — the health pipeline is
TensorFlow (SurfPerch) plus scikit-learn.

**To do:**
- split dependencies into a `station`/edge group: TF (or TFLite runtime),
  scikit-learn, soundfile, librosa, sqlalchemy, fastapi — no torch, no xgboost,
  no optuna, no matplotlib/seaborn;
- benchmark `ReefHealthPipeline.run()` per 60 s capture on the target board; if
  it is too slow, export SurfPerch to **TFLite/ONNX** and re-validate that the
  exported embeddings reproduce the 0.85 / 0.79 numbers (do not assume they do);
- `librosa.resample` on every segment is CPU-heavy — prefer capturing natively
  at 32 kHz where the hydrophone allows, or use a cheaper polyphase resampler.

### 5.1 Default backend is the unvalidated one
`PlatformConfig.assessor_backend` defaults to `"heuristic"`
(`reef_ai/config.py:76`), which is explicitly **not a validated health model**.
A field station must default to `"pipeline"`, and `build_station()` should fail
fast at startup if the checkpoints under `artifacts/checkpoints/` are missing
rather than discovering it on the first cycle, hours into a deployment.

---

## 6. Nothing actually runs the loop unattended (P1)

- `CycleScheduler` (`reef_ai/scheduler/jobs.py`) is **never instantiated
  anywhere** — no startup hook in `reef_ai/api/app.py`, no endpoint, no CLI.
  The only way to run a cycle today is a manual API call or
  `scripts/run_station_cycle.py`. Wire it to the app lifespan, expose
  start/stop/status endpoints, and implement the "adaptive" interval mode the
  docstring promises.
- **No crash recovery in `run_cycle`.** An exception after the baseline capture
  (device unplugged, disk full, TF OOM) leaves a recording + health estimate
  persisted with no experiment row — orphaned data with no way to tell it from
  a completed cycle. Wrap the cycle, record a failed/aborted experiment state,
  and ensure the amp is muted on the error path.
- **No process supervision.** Need a systemd unit (or equivalent) with restart,
  plus start-on-boot.
- The FastAPI `_station` global (`reef_ai/api/app.py:39`) is lazily built and
  not thread-safe; two concurrent first requests can build two stations, two
  engines, and two sound-library seeds. Build it in a startup hook instead.

---

## 7. Storage and database durability (P1)

- **No retention policy and no disk-space guard.** Recordings are written
  indefinitely and referenced by absolute path. On an SD card, continuous or
  hourly capture fills the disk and the station dies silently. Add a retention
  rule (age/size based), a free-space precondition before each capture, and
  FLAC compression as an option.
- **Absolute paths in the DB** (`recordings.path`) break the moment data is
  copied off the device. Store paths relative to a configured data root.
- **SQLite is not configured for power loss.** `make_engine`
  (`reef_ai/db/session.py`) sets no `journal_mode=WAL` and no `synchronous`
  pragma. An unplanned power cut mid-write can corrupt the database that holds
  the entire deployment record. Enable WAL + `synchronous=FULL` (or NORMAL with
  a UPS/clean-shutdown path), and add a periodic backup/export.
- No schema migrations (`Base.metadata.create_all` only). Once a device is in
  the water, a schema change needs a migration path — add Alembic before the
  first deployment, not after.

---

## 8. Timekeeping (P1)

Every timestamp uses `datetime.now(timezone.utc)`. An offline embedded board
without a battery-backed RTC boots at epoch or at its last-known time, so:

- before/after ordering and the `cooldown_s` check
  (`reef_ai/experiments/runner.py:104-107`) become meaningless;
- diel logic (`allowed_hours`, `_select_category`) picks the wrong soundscape —
  and note `run_cycle` uses **local** hour via `.astimezone()`, which on a
  UTC-only field image will not be local solar time at the reef.

**To do:** require an RTC or GPS time source, record a `time_source` +
`clock_confidence` per recording, and refuse to run experiment cycles when the
clock is unsynchronised. Configure the site's timezone/longitude explicitly
rather than relying on the host locale.

---

## 9. Observability (P2)

- `reef_ai/telemetry/events.py` is a stub whose `emit()` is **never called from
  anywhere in the codebase**. There is no event log, so a field failure leaves
  no trace beyond whatever stdout was captured. Instrument capture, assess,
  decide, play, and error paths; persist events to a table.
- No device self-test. Add a `selftest()` per driver (capture 1 s and check the
  signal is not silent/railed; play a short test tone; read every sensor) and a
  `/diagnostics` endpoint, so a diver can verify the unit before it goes down.
- `/status` reports config and latest health but no device state — add device
  health, free disk, battery, clock status, last successful cycle.
- No remote reporting path (store-and-forward on surfacing / periodic uplink).

---

## 10. Smaller correctness fixes (P2)

- `Recorder._probe` (`reef_ai/monitoring/recorder.py:78-83`) swallows any
  exception and returns `sample_rate=0` with the *requested* duration. On
  hardware that turns a broken/truncated WAV into a plausible-looking database
  row. Fail the capture instead.
- `load_segments` silently discards an incomplete trailing segment, and
  `HeuristicBackend.assess` raises if a capture yields no complete 5 s segment
  (`reef_ai/health_model/assessor.py:148`). Make the minimum capture length a
  validated config constraint (`baseline_seconds`/`post_seconds` ≥ one segment).
- `seed_sound_library` seeds playback stimuli from
  `datasets/tutorial_sample_data` (`reef_ai/playback/seed.py`) — explicitly
  stand-in material. A real deployment needs a **curated, calibrated
  healthy-reef playlist** with known provenance; block seeding from the tutorial
  pool when `hardware_profile != "mock"`.
- The API binds and authenticates nothing. On a field device decide explicitly:
  loopback-only + local UI, or an auth token; do not expose an unauthenticated
  playback-control API on a shared network.
- No test coverage for hardware drivers. `tests/reef_ai/` covers the cycle,
  decision policy, report, and pipeline backend, but there are no
  contract/conformance tests for the `Hydrophone`/`Speaker`/`SensorArray`
  protocols. Write one shared conformance suite that mock *and* real drivers
  must pass.

---

## Suggested order of work

1. Driver config + registry, real `Hydrophone`, real `SensorArray`, real
   `Speaker` with amp control (§1) — plus the driver conformance test suite.
2. Fix the playback/post-capture overlap and add measured playback end (§2).
3. Calibration chain, in and out (§3).
4. Battery cutoff, duty-cycle budget, watchdog mute (§4).
5. Edge dependency group + pipeline benchmark; make `pipeline` the default
   backend with a startup checkpoint check (§5).
6. Scheduler wiring, crash recovery, systemd supervision (§6).
7. Storage retention, relative paths, SQLite WAL, migrations (§7).
8. RTC/time-source handling (§8).
9. Telemetry, self-test, `/diagnostics` (§9), then §10.

Items 1–4 are the ones where the current code is not merely incomplete but
would produce **misleading scientific output** if run on hardware as-is.
