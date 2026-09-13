# Running the reef station on a Raspberry Pi 4

Bench bring-up for a **Pi 4 (4 GB)** with the real hardware attached: USB
hydrophone, MAX98357A I²S amplifier + waterproof speaker, DS18B20 temperature
probe. By the end you will have a station that captures real audio, scores it
with the validated model, emits a stimulus through the amplifier, and records
the whole thing — with every step verified rather than assumed.

Read §11 before you put anything in the water. Several things are deliberately
not ready for an unattended deployment.

**Time:** about 90 minutes, most of it waiting on the TensorFlow install.

---

## 0. Board assumptions

This guide targets a **Raspberry Pi 4 (4 GB)** and it is the only board the repo
ships a config for:

| | |
|---|---|
| Config file | `configs/station_pi4.yaml` |
| `hardware.profile` | `pi4-v1` |
| RAM | 4 GB — the binding constraint |
| GPIO pin factory | `lgpio` |

The profile string is written to the `deployments` table so field data is never
mislabelled as simulation, and so data stays distinguishable if you later add a
second board. RAM and CPU are why §9 measures the real per-capture time instead
of assuming the loop can keep up — do not skip it.

---

## 1. OS, Python, system packages

Any current Raspberry Pi OS (64-bit) works. The interpreter minor version is
**not** the thing that matters — the pinned `scikit-learn`/`numpy` in §3 are.

```bash
uname -m          # expect aarch64. If you see armv7l you installed 32-bit OS; reflash.
python3 --version # 3.11 (Bookworm) or 3.13 (Trixie) are both fine
free -h           # confirm you really have 4 GB
```

```bash
sudo apt update
sudo apt install -y libportaudio2 libsndfile1 python3-venv python3-dev git \
                    alsa-utils sqlite3
```

(`alsa-utils` provides `aplay`/`arecord` used in §4; `sqlite3` is used in §8.)

`libportaudio2` backs `sounddevice` (capture and playback) and `libsndfile1`
backs `soundfile` (WAV I/O). Without them the drivers fail at construction with
an audio-backend error, not at import.

**Swap.** TensorFlow on 4 GB is the tightest part of this build. Give yourself
headroom before the install rather than debugging an OOM kill later:

```bash
sudo dphys-swapfile swapoff
sudo sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=2048/' /etc/dphys-swapfile
sudo dphys-swapfile setup && sudo dphys-swapfile swapon
free -h    # expect ~2 GB swap
```

> Do not try `uv sync` here. `pyproject.toml` restricts resolution to
> `win32/AMD64` and pins torch to a CUDA Windows index, so the lock cannot
> resolve on aarch64 at all. That is what `requirements-station.txt` is for.

---

## 2. Get the code, then the payload that is not in git

```bash
git clone <your-remote> ~/bioacustic
cd ~/bioacustic
```

First, check the clone is complete. A `.gitignore` pattern without a leading
slash matches at every depth, which is an easy way to exclude a source package
by accident and not find out until an import fails deep in a run:

```bash
python3 - <<'EOF'
import pathlib
missing = [p for p in ("reefhealth/datasets", "reefhealth/inference",
                       "reefhealth/models", "reef_ai/hardware")
           if not pathlib.Path(p, "__init__.py").exists()]
print("MISSING PACKAGES:", missing) if missing else print("package tree OK")
EOF
```

If anything is listed, the fix is on the dev box, not here: un-ignore it
(`/datasets/`, not `datasets/`), commit, and pull again.

**A clone gives you code only.** `.gitignore` excludes `artifacts/`, `datasets/`
and `surfperch-tensorflow2-1-v1/`, so the model and the checkpoints have to be
copied across separately. Everything resolves relative to the repository root
(`reefhealth/paths.py`) and there is no environment-variable override, so these
must land at exactly these paths **inside the clone**.

| Path (relative to repo root) | Size | Needed for | If missing |
|---|---|---|---|
| `surfperch-tensorflow2-1-v1/` | 97 MB | embeddings | `FileNotFoundError` on first assess |
| `artifacts/checkpoints/index_health_logistic_regression.pkl` | 6 KB | health estimator | `FileNotFoundError` on first assess |
| `artifacts/checkpoints/reefset_embedding_probe.pkl` | 646 KB | fish-call features | **silent** — every fish feature becomes zero |
| `datasets/seed_pool/` (~5 WAVs) | ~28 MB | seeding the playback library | empty library; cycles abort playback |

That third row is the dangerous one, and §5 exists to catch it.

### Build the seed pool on the dev box first

The station seeds its playback library once, on first boot, from at most six
clips — preferring filenames starting with `H.` (`reef_ai/playback/seed.py`).
With `hydrophone.backend: usb` the mock capture pool is never used for capture,
so you need those few files and **not** the 1.5 GB tutorial dataset.

On the Windows dev box:

```powershell
mkdir datasets\seed_pool
Get-ChildItem datasets\tutorial_sample_data\sample_data\H.*.wav |
  Select-Object -First 5 | Copy-Item -Destination datasets\seed_pool
```

### Copy it over

Pick whichever suits you. Sizes above; roughly 125 MB in total.

**rsync over the network** (from WSL/Git Bash on the dev box):

```bash
cd /c/Users/dark0/dev/PROJECTS/bioacustic
rsync -avP surfperch-tensorflow2-1-v1 pi@raspberrypi.local:~/bioacustic/
rsync -avP artifacts/checkpoints      pi@raspberrypi.local:~/bioacustic/artifacts/
rsync -avP datasets/seed_pool         pi@raspberrypi.local:~/bioacustic/datasets/
```

**scp** (same three paths, if you do not have rsync):

```bash
scp -r surfperch-tensorflow2-1-v1 pi@raspberrypi.local:~/bioacustic/
ssh pi@raspberrypi.local 'mkdir -p ~/bioacustic/artifacts ~/bioacustic/datasets'
scp -r artifacts/checkpoints pi@raspberrypi.local:~/bioacustic/artifacts/
scp -r datasets/seed_pool    pi@raspberrypi.local:~/bioacustic/datasets/
```

**USB stick** — copy those same three directories to the stick, then on the Pi:

```bash
cp -r /media/pi/<STICK>/surfperch-tensorflow2-1-v1 ~/bioacustic/
mkdir -p ~/bioacustic/artifacts ~/bioacustic/datasets
cp -r /media/pi/<STICK>/checkpoints ~/bioacustic/artifacts/
cp -r /media/pi/<STICK>/seed_pool   ~/bioacustic/datasets/
```

Verify the layout before moving on:

```bash
cd ~/bioacustic
ls surfperch-tensorflow2-1-v1/saved_model.pb \
   artifacts/checkpoints/index_health_logistic_regression.pkl \
   artifacts/checkpoints/reefset_embedding_probe.pkl
ls datasets/seed_pool/ | head
```

> The seeded clips are **stand-in tutorial material**, not a curated,
> calibrated healthy-reef playlist. Their absolute paths are written into the
> database on first boot, so do not move them afterwards. See
> `docs/HARDWARE_READINESS.md` §10.

---

## 3. Install the Python dependencies

```bash
cd ~/bioacustic
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-station.txt     # several minutes; TF is a large wheel
```

`scikit-learn`, `numpy` and `scipy` are pinned to **exact** versions in that
file. This is not tidiness: the checkpoints are raw `pickle.load`, so the
unpickling environment has to match the one that created them. Loosening those
pins produces either an `InconsistentVersionWarning` and a subtly wrong model,
or an outright unpickling failure.

**If TensorFlow will not install** (no aarch64 wheel for your Python version),
you can still bring the hardware up — set `assessor_backend: heuristic` in
`configs/station_pi4.yaml` and continue. Be clear about what that costs: the
heuristic backend is explicitly **not a validated health model**, and its
`model_version` says so. Getting the validated model onto a board in that state
means the TFLite export in `docs/HARDWARE_READINESS.md` §5, which is open work.

---

## 4. Enable I²S and 1-Wire, then wire it up

Add to `/boot/firmware/config.txt` (it is `/boot/config.txt` on pre-Bookworm):

```ini
dtoverlay=hifiberry-dac     # generic I2S DAC overlay; drives the MAX98357A
dtoverlay=w1-gpio           # DS18B20 1-Wire on BCM4
```

Reboot, then confirm the kernel actually created both:

```bash
aplay -l                      # expect a snd_rpi_hifiberry_dac card
ls /sys/bus/w1/devices/       # expect a 28-* entry (the DS18B20)
arecord -l                    # expect your USB hydrophone
```

If `28-*` is absent, the probe is miswired or missing its pull-up — fix that now
rather than letting `temperature_c` come back `None` later.

### Wiring

**MAX98357A → Pi 4** (BCM numbering):

| Amp pin | Pi 4 BCM | Physical pin | Note |
|---|---|---|---|
| LRC | 19 | 35 | I²S word select |
| BCLK | 18 | 12 | I²S bit clock |
| DIN | 21 | 40 | I²S data |
| SD | 17 | 11 | amp enable — matches `amp_enable_pin: 17` |
| GAIN | — | — | leave floating for 9 dB, or strap per datasheet |
| VIN | 5V | 2 / 4 | see power note |
| GND | GND | 6 / 9 / … | common ground with the Pi |

**DS18B20**: data → BCM4 (physical 7), VDD → 3V3, GND → GND, plus a **4.7 kΩ
pull-up** between data and 3V3.

BCM17 is clear of the I²S trio (18/19/21) and of BCM4, so there is no pin
conflict in this layout.

> **Power.** A class-D amplifier and a hydrophone preamp sharing one 5 V rail is
> a reliable way to inject switching noise straight into your captures — which
> corrupts every acoustic index downstream, silently. Use a solid 3 A supply at
> minimum, keep the amp's ground return away from the preamp's, and prefer a
> separate supply for the amplifier if you have one. §7 will tell you if the
> noise floor is bad, but clean power is cheaper than debugging it.

---

## 5. Pre-flight: prove the model loads *before* trusting a cycle

**Do not skip this.** Nothing in the station is loaded at startup — the pipeline
is built lazily on the first `assess()`, and TensorFlow loads later still. A Pi
with a missing model boots perfectly cleanly and then dies mid-cycle. Worse, a
missing ReefSet probe does not raise at all: the code checks `if
probe_path.exists()`, leaves the probe as `None`, and the warning is swallowed
by a module-level `warnings.filterwarnings("ignore")`. You get a health score
with every fish-call feature silently zeroed.

Force the load now, and assert the probe is really there:

```bash
cd ~/bioacustic && source .venv/bin/activate
python - <<'EOF'
from reefhealth.inference.pipeline import ReefHealthPipeline
pipe = ReefHealthPipeline.from_checkpoint()
assert pipe.reefset_probe is not None, \
    "ReefSet probe missing -- fish-call features would be silently all-zero"
print("health estimator + ReefSet probe loaded OK")
EOF
```

Then run the pipeline smoke test, which actually pushes audio through SurfPerch
(the `slow` marker is deselected by default, so ask for it explicitly):

```bash
python -m pytest tests/reef_ai -q -m slow
```

Expect 3 passed. This is your proof that the 97 MB model and the checkpoints
survived the copy intact.

If you did not copy `datasets/seed_pool`, the suite falls back to a handful of
**synthetic** WAVs and says so in a warning. The run still proves what this step
is for — the checkpoints and SavedModel load and the pipeline executes — but any
health score it prints is meaningless. To test against real recordings from a
pool somewhere else, point it there:
`REEF_AI_TEST_AUDIO=/path/to/wavs python -m pytest tests/reef_ai -q -m slow`.

The plain suite works here too, and is a good broader check of the install:

```bash
python -m pytest tests/reef_ai -q     # expect 45 passed, 6 deselected
``` It is also the first time TF loads, so it will be
slow and is a good early warning of memory trouble.

---

## 6. Device selftest

```bash
python scripts/hardware_selftest.py --config configs/station_pi4.yaml
```

It exercises each driver in turn and exits non-zero on any hard failure, so it
can gate a deploy script. Section 2 of its output lists every PortAudio device
with its index and name.

**Use those names to fill in the config.** Edit `configs/station_pi4.yaml` and
set `hardware.hydrophone.device` and `hardware.speaker.device` to substrings of
the real device names. Prefer a name substring over a numeric index — USB
indices move between boots, and an index that silently points at the wrong
device is exactly the sort of fault this project is built to avoid. Also set
`site_name`, which ends up attached to every recording.

Reading the result:

- **PASS** — that check genuinely passed.
- **FAIL** — stop and fix. The message names the cause.
- **WARN** — honest limitation, not a fault. You will see warnings for the
  uncalibrated capture and projector chains (§11), and they are correct: the
  station has no sensitivity figure yet.

Section 4 emits a 1 kHz tone and drives the amp-enable line around it. **Listen
for it**, and confirm the report shows the amp muted both before and after. If
you would rather not emit sound (unit already in water, or a dry transducer),
pass `--skip-playback`.

Re-run until it exits 0 with no FAIL lines.

---

## 7. Hardware conformance tests

```bash
REEF_AI_HW_CONFIG=configs/station_pi4.yaml python -m pytest tests/reef_ai -q -m hardware
```

`REEF_AI_HW_CONFIG` defaults to `configs/station_pi4.yaml`, so the env var is
only needed if you point the suite at a different rig. Pointed at the wrong
config, these tests fail in ways that look like hardware faults but are not —
e.g. `cannot capture at 32000 Hz` when the interface offers only 44100/48000, or
`No output device matching ...` when the card name does not match.

These are the behavioural guarantees the rest of the platform relies on, and
both the mock and the real drivers must satisfy them. On real hardware they
assert that:

- the capture honours the **requested** sample rate and duration, and is not
  silent, not clipping, and dropped no frames;
- the speaker reports a **measured** end time (not a predicted one) and leaves
  the amplifier muted after `stop()`;
- the sensors return a real DS18B20 reading, and `None` — never a plausible
  fake — for the depth, GPS and battery hardware this build does not have.

A clipping failure here means your analog preamp gain is too high. Turn it down
and re-run; do not proceed with a clipping capture, because it corrupts every
acoustic index computed from it.

---

## 8. First real cycle

```bash
python scripts/run_station_cycle.py --config configs/station_pi4.yaml --cycles 1
```

The header line should read `hardware=pi4-v1`. Then verify in the database that
what just happened was real:

```bash
sqlite3 artifacts/reef_ai.db <<'SQL'
.mode line
SELECT deployment_id, hardware_profile FROM deployments;
SELECT id, device, sample_rate, calibrated, clipped_fraction, dropped_frames, path
  FROM recordings ORDER BY id DESC LIMIT 2;
SELECT recording_id, model_version, health_score
  FROM health_estimates ORDER BY id DESC LIMIT 2;
SELECT requested_duration_s, duration_s, measured, calibrated
  FROM playback_sessions ORDER BY id DESC LIMIT 1;
SQL
```

Acceptance:

| Check | Expected | Why it matters |
|---|---|---|
| `hardware_profile` | `pi4-v1` | not `mock` — field data must never be labelled simulation |
| two `recordings.path` | distinct, under `artifacts/captures/` | the real driver wrote them, not a pooled file |
| `sample_rate` | `32000` | the rate the model expects |
| `calibrated` | `0` | honest — you have no sensitivity figure yet (§11) |
| `clipped_fraction` / `dropped_frames` | `0.0` / `0` | a clipped or gappy capture invalidates the indices |
| `model_version` | starts with `reefhealth-pipeline:` | **if it starts with `heuristic`, you are not running the validated model** |
| `measured` | `1` | playback end time was observed, not predicted |

That `model_version` row is worth dwelling on. Anything other than the exact
string `"pipeline"` in `assessor_backend` falls through to the heuristic
backend without complaint, so this is the only place the downgrade becomes
visible.

Finally, confirm the post capture really waited: its `started_at` must be at or
after the playback `ended_at` plus `settle_s` (2 s). Otherwise the station
recorded its own stimulus and scored it as a reef response.

### Unplug test

With the station otherwise working, pull the hydrophone and run one more cycle.
It must **raise**, not quietly return stale data. That is the whole point of the
non-mock hardware profile.

---

## 9. Benchmark — the Pi 4 reality check

A 60 s capture at 32 kHz is 12 SurfPerch segments. Measure what that costs here:

```bash
python - <<'EOF'
import time, glob
from reefhealth.inference.pipeline import ReefHealthPipeline
pipe = ReefHealthPipeline.from_checkpoint()
wav = sorted(glob.glob("artifacts/captures/*.wav"))[-1]
pipe.run(wav_path=wav, site="bench")          # warm: loads TF on first call
t = time.perf_counter(); pipe.run(wav_path=wav, site="bench")
print(f"warm run: {time.perf_counter() - t:.1f}s for {wav}")
EOF
```

Compare it against the cycle you intend to run. A full cycle is roughly
*baseline capture (60 s) + assess + playback + settle + post capture (60 s) +
assess*, so two of these inferences land on the critical path. If that total
does not comfortably fit inside your intended interval, the loop falls behind
silently — there is no back-pressure.

Write the number down. It is the input to the TFLite decision in
`docs/HARDWARE_READINESS.md` §5, and it is the number most sensitive to the
board you are on.

---

## 10. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `HardwareError: input device 'USB' not available` | The name substring does not match. Re-run §6 and copy an actual device name into `hardware.hydrophone.device`. The message lists every input it can see. |
| `HardwareError: ... cannot capture at 32000 Hz` | The interface does not support 32 kHz. Set `hardware.hydrophone.sample_rate` to a rate it does support; the pipeline resamples, at some CPU cost. |
| `HardwareError: blocking must be true when an amp_enable_pin is configured` | Safety guard. A non-blocking play cannot know when to mute the amp. Leave `blocking: true`. |
| `HardwareError: gpiozero unavailable` / cannot claim GPIO | `pip install gpiozero lgpio`, and check nothing else holds BCM17. |
| Playback silent, selftest otherwise passing | `hardware.speaker.device` is resolving to HDMI or the headphone jack. Set it to the hifiberry card name from `aplay -l`. Check the SD line is actually wired to BCM17. |
| `InconsistentVersionWarning`, or an unpickling `AttributeError` | scikit-learn version drift. Re-read §3: the pins are exact for a reason. `pip install scikit-learn==1.9.0 numpy==2.4.6 scipy==1.18.0`. |
| Killed / MemoryError during TF load | 4 GB is tight. Confirm the swap step in §1, close everything else, and prefer running the station headless (no desktop session). |
| `model_version` starts with `heuristic` | `assessor_backend` is not exactly `"pipeline"`, or `--backend heuristic` was passed. Check the YAML. |
| `FileNotFoundError: Checkpoint not found` | §2 copy incomplete. The path in the message is exactly where the file must be. |
| Health scores look flat / fish features all zero | The ReefSet probe did not load and said nothing about it. Run the §5 assertion. |
| Cycle aborts with `sound library empty` | `datasets/seed_pool/` is missing or has no `H.*.wav`. See §2. |
| `ModuleNotFoundError: No module named 'reefhealth.datasets'` | The clone is incomplete — a `.gitignore` pattern without a leading slash excluded a source package. Run the §2 completeness check; fix on the dev box and `git pull`. |
| `FileNotFoundError: MockHydrophone: no files matching '*.wav'` | The test audio pool is empty. Copy `datasets/seed_pool` (§2), or set `REEF_AI_TEST_AUDIO` to a directory of WAVs. With neither, the suite synthesizes stand-in audio and warns. |
| Odd DB errors after copying an old `reef_ai.db` | `ensure_schema()` adds missing nullable columns on connect, but it cannot undo other drift. Easiest fix on a bench board: move the old DB aside and let a fresh one be created. |

---

## 11. What is deliberately not ready

This gets you a working, honest **bench and tethered** station. It is not an
unattended deployment, and the gaps are documented rather than hidden. From
`docs/HARDWARE_READINESS.md`:

- **Levels are uncalibrated.** Everything is dBFS, not dB re 1 µPa; every
  recording is stored `calibrated=0` and `spl_db_re_1upa` is NULL. Consequently
  `playback.max_spl_db` **is not an acoustic cap** — it only limits digital
  gain. Procedure to fix: `docs/CALIBRATION.md`.
- **`boat_noise_max = 0.35` was tuned on other recordings**, not on your
  hydrophone. It is a band-power ratio so it survives gain changes, but it still
  depends on this device's frequency response. Re-check it against real site
  captures before trusting it.
- **Nothing runs the loop unattended.** `CycleScheduler` is not wired into the
  app, and there is no systemd unit or start-on-boot (§6 of that document).
- **No retention policy or disk guard.** Captures accumulate until the SD card
  fills, and the station then dies quietly (§7).
- **No battery cutoff or duty-cycle budget** (§4) — and this BOM has no battery
  monitor, so `battery_v` reads `None` regardless.
- **No RTC handling** (§8). An offline Pi without a battery-backed clock boots
  with the wrong time, which makes the cooldown check and the diel soundscape
  selection meaningless.

The amplifier *does* mute on process exit, on fault, and between sessions — that
fail-safe landed with the driver work.
