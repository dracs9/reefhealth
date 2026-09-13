"""Play a reef soundscape through the projector, right now, as loud as is safe.

A bench and demo tool. Unlike ``run_station_cycle.py`` / ``demo_defense.py`` there
is no capture, no health assessment, no decision policy and no database row — it
builds the speaker driver and emits, which is what you want when testing the
amplifier or letting a room actually hear the stimulus.

Why the stock path sounds quiet
-------------------------------
``SoundDeviceSpeaker.play`` is literally ``wav_samples * volume`` — there is no
normalisation anywhere in the playback chain. The seed clips are real reef
recordings sitting at about **-38 dBFS RMS** with peaks as high as -0.1 dBFS: a
27-39 dB crest factor of quiet background punctuated by shrimp snaps. The policy
then asks for ``default_volume`` 0.5 and ``PlaybackCaps.max_volume`` clamps at
0.8, so the station emits near -44 dBFS RMS.

This script raises that two ways: unity digital gain, and an optional **peak-safe
RMS boost** that lifts a clip toward a target RMS but never past the gain that
would clip its loudest sample. The boost is rendered into a temporary copy — the
deployment playback path in ``reef_ai/`` is not touched, byte for byte.

IMPORTANT: this bypasses ``PlaybackController`` and therefore ``PlaybackCaps``.
That is the point of the tool, and it is also why it must never become the
deployment path. The projector is uncalibrated, so "volume" here is a digital
gain and the emitted sound pressure is unknown.

Examples
--------
    python scripts/play_reef.py --list
    python scripts/play_reef.py
    python scripts/play_reef.py --no-boost            # A/B it by ear
    python scripts/play_reef.py --loop 3 --seconds 10
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig            # noqa: E402
from reef_ai.hardware.errors import HardwareError    # noqa: E402
from reef_ai.hardware.registry import build_speaker  # noqa: E402

_POOL = Path("datasets/seed_pool")
# Leave a sliver below full scale: PortAudio clips anything past +-1.0.
_CEILING = 0.99


def dbfs(value: float) -> float:
    return 20.0 * float(np.log10(value)) if value > 0 else -200.0


def measure(path: Path) -> tuple[float, float, int]:
    """Return (peak amplitude, rms amplitude, sample rate) for a WAV."""
    import soundfile as sf

    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    if y.size == 0:
        return 0.0, 0.0, int(sr)
    peak = float(np.max(np.abs(y)))
    rms = float(np.sqrt(np.mean(y.astype("float64") ** 2)))
    return peak, rms, int(sr)


def pool_clips() -> list[Path]:
    return sorted(_POOL.glob("*.wav"))


def list_clips(clips: list[Path]) -> int:
    if not clips:
        print(f"No WAVs under {_POOL}/ — nothing to play.")
        return 1
    print(f"{'#':>2}  {'clip':<44} {'peak':>8} {'rms':>8} {'headroom':>9}")
    for i, p in enumerate(clips):
        peak, rms, _ = measure(p)
        print(f"{i:>2}  {p.name[:44]:<44} {dbfs(peak):>7.1f}  "
              f"{dbfs(rms):>7.1f}  {-dbfs(peak):>7.1f} dB")
    print("\nHeadroom is how much a peak-safe boost can lift a clip before it")
    print("would clip. Pick a high-headroom clip with --index for the loudest")
    print("result; a clip already peaking near 0 dBFS cannot be boosted at all.")
    return 0


def peak_safe_boost(src: Path, target_rms_dbfs: float,
                    out_dir: Path) -> tuple[Path, dict]:
    """Render a louder copy of ``src`` that is guaranteed not to clip.

    Two candidate gains are computed and the smaller wins:

      g_rms  — what it would take to reach the target RMS
      g_peak — the most gain the loudest sample allows before clipping

    Returning which one bound the result matters: when g_peak wins, the caller
    asked for a loudness the clip cannot deliver, and saying so is better than
    quietly under-delivering.
    """
    import soundfile as sf

    y, sr = sf.read(str(src), dtype="float32", always_2d=True)
    peak, rms, _ = measure(src)
    if peak <= 0.0 or rms <= 0.0:
        raise HardwareError(f"{src.name} is digital silence; nothing to boost")

    g_rms = 10.0 ** ((target_rms_dbfs - dbfs(rms)) / 20.0)
    g_peak = _CEILING / peak
    gain = min(g_rms, g_peak)
    bound_by = "peak (clip has no headroom left)" if g_peak < g_rms else "target RMS"

    out = out_dir / f"boosted_{src.stem}.wav"
    sf.write(str(out), (y * np.float32(gain)), sr, subtype="PCM_16")

    return out, {
        "gain_db": dbfs(gain),
        "g_rms_db": dbfs(g_rms),
        "g_peak_db": dbfs(g_peak),
        "bound_by": bound_by,
        "before_peak": dbfs(peak),
        "before_rms": dbfs(rms),
        "after_peak": dbfs(peak * gain),
        "after_rms": dbfs(rms * gain),
    }


def choose(clips: list[Path], args: argparse.Namespace) -> Path:
    if args.path:
        p = Path(args.path)
        if not p.exists():
            raise HardwareError(f"{p} not found")
        return p
    if args.index is not None:
        if not 0 <= args.index < len(clips):
            raise HardwareError(f"--index {args.index} out of range (0..{len(clips) - 1})")
        return clips[args.index]
    # Default: the clip with the most headroom, i.e. the one a peak-safe boost
    # can lift furthest. That is the loudest achievable result without clipping.
    return min(clips, key=lambda p: measure(p)[0])


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=Path("configs/station_pi4.yaml"))
    ap.add_argument("--list", action="store_true", help="show clips and levels, then exit")
    ap.add_argument("--path", type=str, default=None, help="explicit WAV to play")
    ap.add_argument("--index", type=int, default=None, help="index into --list")
    ap.add_argument("--volume", type=float, default=1.0,
                    help="digital gain 0..1 (default 1.0 = unity, the driver's ceiling)")
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--loop", type=int, default=1, help="play this many times")
    ap.add_argument("--target-rms", type=float, default=-20.0,
                    help="peak-safe RMS target in dBFS (default -20)")
    ap.add_argument("--no-boost", action="store_true",
                    help="play the clip untouched, at --volume only")
    args = ap.parse_args()

    clips = pool_clips()
    if args.list:
        return list_clips(clips)
    if not clips and not args.path:
        print(f"No WAVs under {_POOL}/ and no --path given.")
        return 1

    try:
        src = choose(clips, args)
    except HardwareError as exc:
        print(f"{exc}")
        return 1

    print("BENCH TOOL — bypasses PlaybackController, so PlaybackCaps.max_volume")
    print("is NOT enforced here. The projector is uncalibrated: 'volume' is a")
    print("digital gain and the emitted sound pressure is unknown.\n")
    print(f"clip            : {src.name}")

    scratch = Path(tempfile.gettempdir())
    play_path = src
    if not args.no_boost:
        try:
            play_path, info = peak_safe_boost(src, args.target_rms, scratch)
        except HardwareError as exc:
            print(f"boost failed    : {exc}")
            return 1
        print(f"boost applied   : {info['gain_db']:+.1f} dB   "
              f"(bound by {info['bound_by']})")
        print(f"   to reach RMS target needed {info['g_rms_db']:+.1f} dB; "
              f"peak allowed {info['g_peak_db']:+.1f} dB")
        print(f"   peak {info['before_peak']:.1f} -> {info['after_peak']:.1f} dBFS")
        print(f"   rms  {info['before_rms']:.1f} -> {info['after_rms']:.1f} dBFS")
        if info["g_peak_db"] < info["g_rms_db"]:
            print("   NOTE: this clip ran out of headroom before reaching the")
            print("   target. --list shows headroom; pick another with --index.")
    else:
        peak, rms, _ = measure(src)
        print(f"boost           : disabled (--no-boost)")
        print(f"   peak {dbfs(peak):.1f} dBFS, rms {dbfs(rms):.1f} dBFS")

    cfg = PlatformConfig.load(args.config)
    try:
        speaker = build_speaker(cfg)
    except HardwareError as exc:
        print(f"\nFAILED to build the speaker: {exc}")
        return 1

    driver = type(speaker).__name__
    print(f"\ndriver          : {driver}")
    if not getattr(speaker, "emits_sound", True):
        print("This driver emits no sound (simulation). Nothing will be audible.")

    predicted = getattr(speaker, "predicted_spl_db", lambda _v: None)(args.volume)
    print(f"volume          : {args.volume:.2f}")
    print(f"predicted SPL   : "
          f"{f'~{predicted:.1f} dB re 1uPa @1m' if predicted is not None else 'unknown (uncalibrated)'}")

    try:
        for i in range(max(1, args.loop)):
            print(f"\nplaying {args.seconds:.0f}s  [{i + 1}/{max(1, args.loop)}] ...")
            handle = speaker.play(play_path, args.volume, args.seconds)
            speaker.wait()
            emitted = (handle.ended_at - handle.started_at).total_seconds()
            print(f"   emitted {emitted:.2f}s "
                  f"({'measured' if handle.measured else 'PREDICTED'})")
    except KeyboardInterrupt:
        print("\ninterrupted — stopping")
        speaker.stop()
    except Exception as exc:
        print(f"\nplayback failed: {exc}")
        return 1
    finally:
        # Always release the amp enable line, so the projector is never left
        # driving after this process ends.
        getattr(speaker, "close", lambda: None)()

    print("\nDone. No database rows were written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
