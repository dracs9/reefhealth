"""Five-minute defense demo — the real station, on stage, without overclaiming.

A stock cycle (``scripts/run_station_cycle.py``) is ~7.4 minutes: 60 s baseline,
300 s playback, 60 s post, plus two inference passes. That does not fit a defense
slot, and its decision gates (``cooldown_s: 1800``, ``control_fraction: 0.25``)
can also make a live run decline to play at all — a dead demo in front of a jury.

This script runs the *same* station code with short durations and the gates
forced open, in four acts:

  1. It is a real device        — live capture, with the driver's own quality checks
  2. It is autonomous           — a full shortened cycle, audible in the room
  3. The numbers are honest     — validated results, each citing its script
  4. It cannot overclaim        — the report guard rejecting a conclusion, live

Nothing in ``reef_ai/`` is modified or bypassed: the cycle goes through
``ExperimentRunner.run_cycle`` exactly as a deployment would. What changes is
configuration, and every change is printed on screen — presenting a forced
decision as an autonomous one would be the dishonesty this project exists to
avoid.

Run order on the day::

    python scripts/demo_defense.py --warmup      # BEFORE the jury: file cache
    python scripts/demo_defense.py               # the demo itself

TensorFlow loads per *process*, so ``--warmup`` cannot pre-load the model for a
later run — it only warms the page cache (a ~60 s graph build becomes ~35 s). The
demo pays that reduced cost in **act 1**, deliberately, so that act 2 runs
uninterrupted rather than stalling for half a minute immediately after promising
the jury a soundscape.

Rehearse with ``--no-pause`` and time it. If the amplifier fails on the day,
``--no-playback`` degrades act 2 to capture-and-assess rather than dying.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig                                # noqa: E402
from reef_ai.experiments.report import (                                 # noqa: E402
    ConclusionLanguageError,
    assert_observation_only,
)
from reef_ai.station import build_station                                # noqa: E402

# Minimum capture length. `load_segments` slices 5-second segments and
# `assess()` raises if none are complete, so anything shorter cannot be scored.
_MIN_CAPTURE_S = 5.0

# The demo writes here, never to the deployment's own database. This keeps the
# defense run out of the real data *and* sidesteps the 30-minute playback
# cooldown, which reads `last_playback_at` from whatever DB is in use.
_DEMO_DB = Path("artifacts/demo_defense.db")

# Published results, each with the script that regenerates it. The citation is
# the point: a bare number in a slide is a claim, a number next to the command
# that reproduces it is evidence.
_RESULTS = [
    ("Sound-event detection", "0.85 bal-acc, 0.98 top-5", "train_reefset_probe.py"),
    ("Health, cross-site (new reef)", "0.79 bal-acc, AUC 0.89 [0.87-0.90]",
     "train_health_williams.py"),
    ("Health, reef-level", "AUC 0.96 [0.84-1.00]", "calibrate_and_ci.py"),
    ("Health, within-site", "0.92 bal-acc", "train_health_williams.py"),
    ("Health baseline (start)", "0.43 bal-acc", "91 hand-computed indices"),
]


def section(title: str) -> None:
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def pause(enabled: bool) -> None:
    """Wait for a keypress so the presenter controls pacing, not the script."""
    if not enabled or not sys.stdin.isatty():
        return
    try:
        input("\n    [enter to continue] ")
    except (EOFError, KeyboardInterrupt):
        raise SystemExit(0)


def build_config(args: argparse.Namespace) -> PlatformConfig:
    """Load the real station profile, then shorten it for the stage.

    `merge` is recursive and rejects unknown keys, so a typo here fails at load
    rather than silently doing nothing.
    """
    baseline = max(_MIN_CAPTURE_S, args.baseline)
    post = max(_MIN_CAPTURE_S, args.post)

    thresholds = {
        # A silent control or a cooldown skip is correct science and wrong
        # theatre: on stage we need the playback branch to execute every time.
        "control_fraction": 0.0,
        "cooldown_s": 0.0,
        # -1 makes every reef ineligible, so the cycle takes the no-playback
        # branch through the same code path rather than a special case.
        "health_score_max_for_playback": -1.0 if args.no_playback else 100.0,
    }
    return PlatformConfig.load(args.config).merge({
        "db_url": f"sqlite:///{_DEMO_DB.as_posix()}",
        "capture": {"baseline_seconds": baseline, "post_seconds": post},
        "hardware": {"settle_s": args.settle},
        "playback": {"default_duration_s": args.playback,
                     "max_duration_s": args.playback,
                     # Unity instead of the policy's 0.5 and the 0.8 controller
                     # clamp: +6 dB, which is the whole of what can be had without
                     # pre-processing the audio. DEMO ONLY — configs/station_pi4.yaml
                     # keeps max_volume 0.8, because emitted SPL is still unverified
                     # and this projector may end up in water near animals.
                     "default_volume": 1.0,
                     "max_volume": 1.0},
        "thresholds": thresholds,
    })


def act1_device(station, args: argparse.Namespace) -> None:
    """Show that audio is coming off real hardware, measured rather than assumed."""
    section("ACT 1 — this is a real device")

    import sounddevice as sd

    print("Audio interfaces visible to the station:\n")
    for idx, dev in enumerate(sd.query_devices()):
        kind = ("in " if dev["max_input_channels"] else "") + \
               ("out" if dev["max_output_channels"] else "")
        print(f"   {idx}  {dev['name']}  [{kind.strip()}]")

    hydrophone = station.recorder.hydrophone
    print(f"\nCapturing {args.probe:.0f}s live from {type(hydrophone).__name__} ...")
    t0 = time.perf_counter()
    # capture()/last_capture() are the Hydrophone protocol; selftest() exists only
    # on UsbHydrophone. The probe file is deliberately NOT deleted: a mock driver
    # returns pre-existing clips straight out of the dataset pool, and unlinking
    # one would destroy source data.
    path = hydrophone.capture(max(_MIN_CAPTURE_S, args.probe),
                              station.recorder.sample_rate)
    meta = hydrophone.last_capture()
    elapsed = time.perf_counter() - t0

    if meta is None:
        # A driver that reports no provenance (not UsbHydrophone) still has to
        # fall through to the model preload below, or act 2 pays for it.
        print(f"   (driver reports no capture metadata; {elapsed:.1f}s elapsed)")
    else:
        print(f"\n   device          : {meta.device}")
        print(f"   peak / rms      : {meta.peak_dbfs:.1f} / {meta.rms_dbfs:.1f} dBFS")
        print(f"   clipped samples : {meta.clipped_fraction * 100:.3f}%")
        print(f"   dropped frames  : {meta.dropped_frames}")
        print(f"   calibrated      : {meta.calibrated}  "
              f"(SPL {'available' if meta.spl_db_re_1upa is not None else 'unavailable'})")
        print(f"   wall clock      : {elapsed:.1f}s")
    print("\nThe driver measures its own data quality — clipping, dropped frames,")
    print("calibration state — and records all of it per recording. A corrupt")
    print("capture is visible in the database, not inferred later from indices")
    print("it has already skewed.")

    # Load the model HERE, not in act 2. The SurfPerch graph costs ~35 s on a
    # Pi 4 and TensorFlow is loaded per *process*, so a separate --warmup run
    # cannot pay this down — it only warms the OS file cache. Paying it here,
    # narrated, keeps act 2 flowing continuously instead of stalling for half a
    # minute right after promising the jury a soundscape.
    print("\nLoading the health model (SurfPerch graph, one-time per process) ...")
    t0 = time.perf_counter()
    est = station.assessor.assess(path)
    cold = time.perf_counter() - t0
    t0 = time.perf_counter()
    station.assessor.assess(path)
    warm = time.perf_counter() - t0
    print(f"   model           : {est.model_version}")
    print(f"   validated       : {est.is_validated}")
    print(f"   load + first    : {cold:.1f}s   (paid once, now)")
    print(f"   per capture     : {warm:.1f}s   (the number that decides the duty cycle)")


def act2_cycle(station, cfg: PlatformConfig, args: argparse.Namespace) -> None:
    """Run one real cycle end to end, audibly."""
    section("ACT 2 — it runs an autonomous experiment")

    total = (cfg.capture.baseline_seconds + cfg.capture.post_seconds
             + (0.0 if args.no_playback else cfg.playback.default_duration_s
                + cfg.hardware.settle_s))
    if args.no_playback:
        middle = "NO playback (forced ineligible)"
        tail = "Fallback mode: capture and assessment only."
    else:
        middle = (f"playback {cfg.playback.default_duration_s:.0f}s"
                  f"  ->  settle {cfg.hardware.settle_s:.0f}s")
        tail = "Listen for the reef soundscape."
    print(f"baseline {cfg.capture.baseline_seconds:.0f}s  ->  assess  ->  decide"
          f"  ->  {middle}"
          f"  ->  post {cfg.capture.post_seconds:.0f}s  ->  assess")
    print(f"\n~{total:.0f}s of audio plus inference. {tail}")
    if not args.no_playback:
        # Say this out loud: act 2 plays the clip as the station really would,
        # unprocessed. scripts/play_reef.py is the tool for hearing one loud.
        print("Playing at unity gain on the raw clip — the real pipeline, no")
        print("normalisation. Reef audio is quiet by nature (~-38 dBFS RMS).")
    print()

    t0 = time.perf_counter()
    out = station.runner.run_cycle(now_hour=args.hour)
    elapsed = time.perf_counter() - t0

    print(f"experiment id   : {out['experiment_id']}")
    print(f"decision        : {out['decision_reason']}")
    print(f"model           : {out['model_version']}")
    print(f"validated model : {out['validated_assessment']}")
    print(f"cycle wall clock: {elapsed:.1f}s\n")
    print(out["report"])


def act3_results() -> None:
    """The scientific contribution: honest evaluation, and why 0.99 is a lie."""
    section("ACT 3 — the numbers, and how they were earned")

    width = max(len(t) for t, _, _ in _RESULTS)
    for task, result, script in _RESULTS:
        print(f"   {task:<{width}}  {result:<34}  <- {script}")

    print("\n   " + "-" * 62)
    print(f"   {'Random-split CV':<{width}}  {'0.99 bal-acc — DO NOT REPORT':<34}"
          f"  <- leakage demo")
    print("\nThat last row is the important one. Random cross-validation puts")
    print("segments from the SAME recording in both train and test, so the model")
    print("learns recording identity and scores 0.99. The honest numbers come from")
    print("site-grouped CV: train on one reef, test on reefs never seen (0.79).")
    print("\nThe core finding: to learn health rather than location, you must train")
    print("on a site containing BOTH healthy and degraded plots. Training on")
    print("single-condition sites confounds health with where you recorded.")
    print("\nn is small — 3 sites, 15 reef-plots — so intervals are bootstrapped")
    print("over reef-plots, not segments, and reported rather than hidden.")


def act4_guard() -> None:
    """The report layer refuses conclusion language. Demonstrate it failing."""
    section("ACT 4 — the system is built so it cannot overclaim")

    claim = "playback restored the reef"
    print(f'Asking the report layer to emit:  "{claim}"\n')
    try:
        assert_observation_only(claim)
    except ConclusionLanguageError as exc:
        print(f"   ConclusionLanguageError: {exc}")
    else:  # pragma: no cover - would mean the guard regressed
        print("   NO ERROR RAISED — the guard has regressed; do not show this slide.")

    print("\nEvery generated report passes through that guard, and the test suite")
    print("asserts it. The system emits measurable observations, never recovery")
    print("conclusions, because a before/after pair cannot separate a playback")
    print("effect from diel or tidal drift.")

    section("What this demo does NOT show")
    print("  * The hydrophone is in AIR, in this room. The health score you saw is")
    print("    a plumbing demonstration, not reef data.")
    print("  * Capture and projector are UNCALIBRATED: levels are device-relative")
    print("    dBFS, every recording is stored with calibrated=0, and the SPL cap")
    print("    is a digital gain, not a sound-pressure limit.")
    print("  * Playback eligibility was FORCED for this demo. In deployment the")
    print("    station declines to play on healthy or boat-masked reefs, and one")
    print("    cycle in four is a designed silent control.")
    print("  * No silent controls ran here, so nothing observed can be attributed")
    print("    to the playback.")


def warmup(station, args: argparse.Namespace) -> int:
    """Warm the OS file cache and report what a model load actually costs.

    This cannot pre-load the model for a *later* run: TensorFlow is loaded per
    process. What it buys is the SurfPerch files sitting in the page cache, which
    on a Pi 4 takes the graph build from ~60 s to ~35 s. The demo run pays that
    reduced cost inside act 1, by design.
    """
    section("WARMUP — warming the OS file cache")
    print("TensorFlow loads per PROCESS, so this cannot pre-load the model for a")
    print("later run. What it buys: the SurfPerch files land in the page cache,")
    print("which on a Pi 4 cuts the graph build from ~60s to ~35s. The demo pays")
    print("that reduced cost inside act 1, where you are still talking.\n")
    t0 = time.perf_counter()
    path = station.recorder.hydrophone.capture(max(_MIN_CAPTURE_S, args.probe),
                                               station.recorder.sample_rate)
    est = station.assessor.assess(path)
    print(f"   model      : {est.model_version}")
    print(f"   validated  : {est.is_validated}")
    print(f"   cold start : {time.perf_counter() - t0:.1f}s")
    t0 = time.perf_counter()
    station.assessor.assess(path)
    print(f"   warm       : {time.perf_counter() - t0:.1f}s  <- the per-capture cost")
    print("\nFile cache warm. The demo run will still build the graph once, in")
    print("act 1 — that is by design, not a regression.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=Path("configs/station_pi4.yaml"),
                    help="station YAML (default: the Pi 4 hardware profile)")
    ap.add_argument("--baseline", type=float, default=10.0,
                    help=f"baseline capture seconds (min {_MIN_CAPTURE_S:.0f})")
    ap.add_argument("--playback", type=float, default=15.0,
                    help="audible playback seconds")
    ap.add_argument("--post", type=float, default=10.0,
                    help=f"post capture seconds (min {_MIN_CAPTURE_S:.0f})")
    ap.add_argument("--settle", type=float, default=1.0,
                    help="quiet gap between playback and the post capture")
    ap.add_argument("--probe", type=float, default=5.0,
                    help="act 1 live capture seconds")
    ap.add_argument("--hour", type=int, default=6,
                    help="local hour passed to the policy (deterministic)")
    ap.add_argument("--warmup", action="store_true",
                    help="warm the OS file cache and report the model load cost, then exit")
    ap.add_argument("--no-playback", action="store_true",
                    help="fallback: force the reef ineligible so act 2 stays silent")
    ap.add_argument("--no-pause", action="store_true",
                    help="do not wait for a keypress between acts (rehearsal)")
    args = ap.parse_args()

    cfg = build_config(args)
    _DEMO_DB.parent.mkdir(parents=True, exist_ok=True)

    print(f"config          : {args.config}")
    print(f"deployment      : {cfg.deployment_id} @ {cfg.site_name}")
    print(f"hardware profile: {cfg.hardware.profile}")
    print(f"assessor        : {cfg.assessor_backend}")
    print(f"demo database   : {_DEMO_DB}  (the real deployment DB is untouched)")

    try:
        station = build_station(cfg)
    except Exception as exc:
        print(f"\nFAILED to build the station: {exc}")
        print("Run scripts/hardware_selftest.py --config "
              f"{args.config} and resolve the FAIL lines first.")
        return 1

    print(f"sound library   : {station.library.count()} soundscapes")

    if args.warmup:
        return warmup(station, args)

    do_pause = not args.no_pause
    t0 = time.perf_counter()

    act1_device(station, args)
    pause(do_pause)
    act2_cycle(station, cfg, args)
    pause(do_pause)
    act3_results()
    pause(do_pause)
    act4_guard()

    print(f"\n(total runtime {time.perf_counter() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
