# Hardware Readiness — software gaps

What must change in the software before the `reef_ai` station can run on a real
physical device (hydrophone + underwater transducer + sensors on an embedded
board) instead of in simulation.

Status of the codebase today: **P0 is implemented** (sections 1-3 below). Real
drivers exist for all three devices, driver selection is config-driven and
refuses to silently fall back to a mock, the playback/post-capture overlap is
fixed, and the calibration chain is in place (constants currently unset, and
honestly flagged as such). What remains — P1 and P2 — is what stands between a
working in-water run and a *trustworthy unattended* one.

Legend: **P0** = blocks any hardware run · **P1** = blocks a trustworthy /
unattended deployment · **P2** = quality, do before a long field campaign.

Start here on the hardware: **`docs/RASPBERRY_PI_4.md`** — blank board to
verified station, step by step. The single most useful command in it is
`python scripts/hardware_selftest.py --config configs/station_pi4.yaml`.

---

## 1. Drivers and driver selection (P0) — DONE

`reef_ai/hardware/` now contains a real driver per device, each implementing the
Protocols in `interfaces.py` and each covered by the shared conformance suite
`tests/reef_ai/test_hardware_contract.py` (which mock *and* real drivers must
pass; real-driver tests are marked `hardware` and deselected by default).

### 1.1 `UsbHydrophone` — real capture (`usb_hydrophone.py`)
Records `seconds` at `sample_rate` from an explicitly selected device via a
`sounddevice.InputStream` read loop, writes the WAV to a configurable capture
directory, and reports a `CaptureMeta` describing what actually happened: the
applied gain, peak/RMS dBFS, **clipped sample fraction**, **dropped frames**
(counted from PortAudio input-overflow flags), and a silence flag. A missing
device, or a sample rate the device cannot deliver, raises `HardwareError` — it
never returns a stale file.

### 1.2 `I2SSpeaker` — real transducer output (`pi_speaker.py`)
Subclasses the shared `SoundDeviceSpeaker` base (extracted from
`local_speaker.py`; `LaptopSpeaker` is now a thin subclass of the same base).
Adds: explicit output-device selection, a GPIO **amplifier enable line**
(`AmpEnable`) that is muted on construction, asserted only around playback, and
de-asserted from an `atexit` hook so a crash mid-playback cannot leave the amp
driving; blocking playback with a **measured** end time; and calibrated level
mapping. Configuring an amp pin with `blocking: false` is refused at startup —
a non-blocking play cannot know when to mute.

### 1.3 `PiSensorArray` — real sensors (`pi_sensors.py`)
DS18B20 over 1-Wire sysfs, honouring the CRC line (a `NO` discards the reading
rather than rounding garbage into the database). The BOM has no pressure, GPS or
battery hardware, so `depth_m`, `gps_lat/lon` and `battery_v` return `None`.
That is the required behaviour, not a gap.

### 1.4 Driver selection is wired into config
`PlatformConfig.hardware` (`HardwareConfig` → `HydrophoneConfig` /
`SpeakerConfig` / `SensorConfig`) carries per-device backend, device id, sample
rate, gain, amp pin and calibration constants.
`reef_ai/hardware/registry.py` builds drivers from it, and `build_station()`
passes `hardware.profile` through to `get_or_create_deployment`, so field data
is no longer labelled `mock`.

**The fallback rule:** a mock is substituted for a failed driver *only* when
`hardware.profile == "mock"`. Under any other profile a missing device raises
`HardwareError` at startup, and attaching a mock backend to a real profile is
refused outright. The previous behaviour swallowed every exception and returned
a silent `MockSpeaker`.

Also fixed: nested YAML overrides silently produced raw dicts instead of
dataclasses (`_from_plain` compared a stringified annotation against a class),
which would have made the whole hardware block unusable from a config file.

**Still open:** `configs/station_pi4.yaml` ships with a placeholder capture device
name (`USB`) — set it from the selftest device listing. Prefer a name substring
over an index; USB indices move between boots.

---

## 2. Playback / post-capture overlap (P0) — DONE

`ExperimentRunner.run_cycle` now waits for emission to finish before the post
capture, via `_await_playback`:

1. drivers that emit nothing (the mock) skip the wait entirely, so simulation
   stays fast;
2. drivers exposing `wait()` are trusted — a blocking driver has already
   returned after its stream drained, a non-blocking one blocks here;
3. drivers with neither fall back to sleeping out the handle's *predicted*
   window, which is the weakest case and is marked as such.

A configurable **settle delay** (`hardware.settle_s`, default 2 s) then keeps
reverberation and the amplifier power-down transient out of the response
recording.

`PlaybackHandle` carries `requested_duration_s` and `measured`, and the
`playback_sessions` row records both, so a predicted end time can never be
mistaken for an observed one. Playback and post-capture are wrapped so any
exception mutes the speaker on the way out.

`POST /recordings/stop` (a no-op stub) and the documented-but-unimplemented
`continuous` capture mode have been removed from the API surface rather than
left to mislead a field operator. `POST /playback/stop` remains as the
emergency-stop primitive.

**Still open:** a rolling-buffer capture mode, if continuous monitoring is
wanted, and recording an aborted cycle as a failed experiment row (section 6).

---

## 3. Calibration (P0/P1) — chain DONE, constants UNSET

`reef_ai/hardware/calibration.py` implements both directions: `dbfs_to_spl()`
(capture) and `spl_cap_to_gain()` / `gain_to_spl()` (projector). Every function
returns `None` when a constant is missing, so an uncalibrated station reports
dBFS and flags `calibrated = 0` instead of emitting a fabricated dB re 1 µPa
figure.

The constants are persisted **on the recording row**
(`sensitivity_db_re_1v_per_upa`, `system_gain_db`, `full_scale_v`, `gain_db`,
plus `peak_dbfs`, `rms_dbfs`, `spl_db_re_1upa`, `clipped_fraction`,
`dropped_frames`, `device`), so captures stay interpretable after a hardware
change. `playback_sessions` gained `calibrated` and `spl_db` alongside
`requested_duration_s` / `measured`. `PlaybackCaps.max_spl_db` is converted to a
digital gain by the controller once the projector is calibrated.

Schema note: `create_all` never adds columns to an existing database, so
`ensure_schema()` (`db/session.py`) issues additive `ALTER TABLE ... ADD COLUMN`
for missing nullable columns. It is deliberately minimal — Alembic is still
required before the first long deployment (section 7).

**Still open, and it needs the physical rig:**
- measure the constants and put them in the config — procedure in
  **`docs/CALIBRATION.md`**. Until then `playback.max_spl_db` is *not* enforced
  acoustically and all levels are device-relative;
- re-tune `DecisionThresholds.boat_noise_max = 0.35` against real captures at
  the deployment site. It is a band-power ratio, so it survives a gain change,
  but it still depends on this hydrophone's frequency response.

---

## 4. Safety and power (P1)

The station drives a sound source at live animals, unattended, on a battery.

- **No battery awareness.** `battery_v` is read, stored in the `environment`
  table, and then never used. `DecisionContext`
  (`reef_ai/decision_engine/base.py`) has no battery field, so the policy
  cannot refuse the highest-draw action (playback) on a dying battery.
  → add `battery_v` to `DecisionContext` and a low-voltage cutoff rule in
  `RuleBasedPolicy.decide`, ahead of the cooldown check.
  Note the current BOM has no battery-voltage sensor at all, so `PiSensorArray`
  reports `None` — the sensor is a prerequisite for this rule.
- **No daily duty-cycle limit.** `cooldown_s` spaces playbacks but nothing caps
  total emission per day. Add a per-day playback budget (seconds) enforced in
  the policy from the `playback_sessions` table.
- **Watchdog / fail-safe mute — partly done.** `AmpEnable` mutes on
  construction, after every playback, on `stop()`, and from an `atexit` hook, so
  a crashing process no longer leaves the amp driving. A *hardware* watchdog
  (independent of the Python process) is still missing.
- **No thermal / over-current hook** on the amplifier.
- `/playback/stop` exists and is the right emergency-stop primitive — keep it,
  and make sure it is reachable without the full station being healthy.

---

## 5. Compute stack will not install on an embedded board (P1)

`pyproject.toml` pins `torch==2.10.0+cu130` / `torchvision` / `torchaudio` from
the CUDA 13.0 Windows index, and restricts resolution to
`sys_platform == 'win32' and platform_machine == 'AMD64'`. The lock cannot
resolve on aarch64 Linux at all.

Also note **torch is not used by the inference path** — the health pipeline is
TensorFlow (SurfPerch) plus scikit-learn.

**Partly done:** `requirements-station.txt` is a plain pip list for the board —
TF, scikit-learn, soundfile, librosa, sqlalchemy, fastapi, sounddevice,
gpiozero/lgpio — with no torch, xgboost, optuna or plotting stack. The Windows
lock and `[tool.uv]` markers are deliberately left untouched, because a
re-resolve there risks swapping the CUDA torch build for a CPU one.

**To do:**
- benchmark `ReefHealthPipeline.run()` per 60 s capture on the target board; if
  it is too slow, export SurfPerch to **TFLite/ONNX** and re-validate that the
  exported embeddings reproduce the 0.85 / 0.79 numbers (do not assume they do);
- `librosa.resample` on every segment is CPU-heavy — prefer capturing natively
  at 32 kHz where the hydrophone allows, or use a cheaper polyphase resampler.
  `configs/station_pi4.yaml` captures at 48 kHz because that interface offers
  only 44100/48000, so every segment on this board is resampled.

### 5.1 Default backend is the unvalidated one
`PlatformConfig.assessor_backend` defaults to `"heuristic"`, which is explicitly
**not a validated health model**. `configs/station_pi4.yaml` sets `pipeline`, and
the selftest warns when a non-mock profile is paired with a non-pipeline
backend — but the code default is unchanged, and `build_station()` still does
not fail fast when the checkpoints under `artifacts/checkpoints/` are missing.
It should, rather than discovering it on the first cycle hours into a
deployment.

---

## 6. Nothing actually runs the loop unattended (P1)

- `CycleScheduler` (`reef_ai/scheduler/jobs.py`) is **never instantiated
  anywhere** — no startup hook in `reef_ai/api/app.py`, no endpoint, no CLI.
  The only way to run a cycle today is a manual API call or
  `scripts/run_station_cycle.py`. Wire it to the app lifespan, expose
  start/stop/status endpoints, and implement the "adaptive" interval mode the
  docstring promises.
- **Crash recovery in `run_cycle` — partly done.** The playback and post-capture
  phases are now wrapped so the speaker is muted on the error path, but an
  exception still leaves a recording + health estimate persisted with no
  experiment row: orphaned data with no way to tell it from a completed cycle.
  Record a failed/aborted experiment state.
- **No process supervision.** Need a systemd unit (or equivalent) with restart,
  plus start-on-boot.
- The FastAPI `_station` global (`reef_ai/api/app.py`) is lazily built and
  not thread-safe; two concurrent first requests can build two stations, two
  engines, and two sound-library seeds. Build it in a startup hook instead.

---

## 7. Storage and database durability (P1)

- **No retention policy and no disk-space guard.** Recordings are written
  indefinitely and referenced by absolute path. On an SD card, hourly capture
  fills the disk and the station dies silently. Add a retention rule (age/size
  based), a free-space precondition before each capture, and FLAC compression as
  an option. This matters more now that `UsbHydrophone` writes a new WAV per
  capture instead of the mock re-serving a fixed pool.
- **Absolute paths in the DB** (`recordings.path`) break the moment data is
  copied off the device. Store paths relative to a configured data root.
- **SQLite is not configured for power loss.** `make_engine`
  (`reef_ai/db/session.py`) sets no `journal_mode=WAL` and no `synchronous`
  pragma. An unplanned power cut mid-write can corrupt the database that holds
  the entire deployment record. Enable WAL + `synchronous=FULL` (or NORMAL with
  a UPS/clean-shutdown path), and add a periodic backup/export.
- No schema migrations. `ensure_schema()` covers additive nullable columns only;
  once a device is in the water, anything else needs a real migration path — add
  Alembic before the first deployment, not after.

---

## 8. Timekeeping (P1)

Every timestamp uses `datetime.now(timezone.utc)`. An offline embedded board
without a battery-backed RTC boots at epoch or at its last-known time, so:

- before/after ordering and the `cooldown_s` check become meaningless;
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
  decide, play, and error paths; persist events to a table. (Capture problems —
  clipping, dropped frames, silence — are now logged as warnings and persisted
  on the recording row, which is a start.)
- **Device self-test — done as a script.** `scripts/hardware_selftest.py`
  exercises every driver (capture and check the signal is not silent/clipped,
  play a test tone through the amp line, read every sensor) and exits non-zero
  on failure. Still to do: expose it as a `/diagnostics` endpoint so a diver can
  verify the unit without a shell.
- `/status` reports config and latest health but no device state — add device
  health, free disk, battery, clock status, last successful cycle.
- No remote reporting path (store-and-forward on surfacing / periodic uplink).

---

## 10. Smaller correctness fixes (P2)

- `Recorder._probe` (`reef_ai/monitoring/recorder.py`) swallows any exception
  and returns `sample_rate=0` with the *requested* duration. On hardware that
  turns a broken/truncated WAV into a plausible-looking database row. Fail the
  capture instead.
- `load_segments` silently discards an incomplete trailing segment, and
  `HeuristicBackend.assess` raises if a capture yields no complete 5 s segment
  (`reef_ai/health_model/assessor.py`). Make the minimum capture length a
  validated config constraint (`baseline_seconds`/`post_seconds` ≥ one segment).
- `seed_sound_library` seeds playback stimuli from
  `datasets/tutorial_sample_data` (`reef_ai/playback/seed.py`) — explicitly
  stand-in material. A real deployment needs a **curated, calibrated
  healthy-reef playlist** with known provenance; block seeding from the tutorial
  pool when `hardware_profile != "mock"`.
- The API binds and authenticates nothing. On a field device decide explicitly:
  loopback-only + local UI, or an auth token; do not expose an unauthenticated
  playback-control API on a shared network.

---

## Suggested order of work

Done (P0): driver config + registry, real `Hydrophone` / `SensorArray` /
`Speaker` with amp control, plus the driver conformance suite (1) · playback /
post-capture ordering with measured end times (2) · the calibration chain, in
and out (3).

Next:

1. **Measure the calibration constants** on the real rig
   (`docs/CALIBRATION.md`) and re-tune `boat_noise_max` from site captures —
   levels are only device-relative until this is done.
2. Battery cutoff, duty-cycle budget, thermal hook (4). The amp mute-on-exit
   fail-safe already landed with the driver work; the battery rule needs a
   voltage sensor that the BOM does not yet include.
3. Benchmark the pipeline on the board and, if needed, export SurfPerch to
   TFLite and **re-validate** the 0.85 / 0.79 numbers. Make `pipeline` the code
   default and fail fast on missing checkpoints (5).
4. Scheduler wiring, aborted-experiment rows, systemd supervision (6).
5. Storage retention, relative paths, SQLite WAL, Alembic (7).
6. RTC / time-source handling (8).
7. `/diagnostics` endpoint and the event log (9), then (10).

Items 1 and 2 are the ones where the current code is not merely incomplete but
would produce **misleading scientific output** or unsafe emission if trusted
as-is.
