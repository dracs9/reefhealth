"""Play a reef soundscape loudly, with nothing on screen but "playing" and "done".

A presentation tool. No capture, no health assessment, no sensors (so no
temperature, level or frequency readouts), no database rows — only the speaker.

Loudness
--------
The seed clips sit near -38 dBFS RMS with shrimp-snap peaks near 0 dBFS, so the
peak-safe boost in ``play_reef.py`` runs out of headroom almost immediately. This
script instead lifts the clip to ``--target-rms`` (default -14 dBFS) and passes it
through a tanh soft limiter, so samples stay inside full scale and only the brief
snap transients are rounded off. ``--gentle`` uses the distortion-free peak-safe
boost instead. Processing is rendered into a temporary copy; ``reef_ai/`` is not
touched.

IMPORTANT: like ``play_reef.py`` this bypasses ``PlaybackController`` and hence
``PlaybackCaps``. It is a demo tool and must never become the deployment path.
The projector is uncalibrated, so the emitted sound pressure is unknown.

Examples
--------
    python scripts/play_quiet.py
    python scripts/play_quiet.py --speaker laptop --seconds 10
    python scripts/play_quiet.py --loop 0            # until Ctrl+C
    python scripts/play_quiet.py --gentle            # no soft limiting
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from play_reef import dbfs, peak_safe_boost, pool_clips  # noqa: E402
from reef_ai.config import PlatformConfig                # noqa: E402
from reef_ai.hardware.registry import build_speaker      # noqa: E402

_CEILING = 0.99


def render_loud(src: Path, target_rms_dbfs: float, out_dir: Path) -> Path:
    """Write a copy of ``src`` raised to the target RMS and soft-limited."""
    import soundfile as sf

    y, sr = sf.read(str(src), dtype="float32", always_2d=True)
    y = y.mean(axis=1, dtype=np.float64)
    rms = float(np.sqrt(np.mean(y ** 2))) if y.size else 0.0
    if rms > 0.0:
        y = y * 10.0 ** ((target_rms_dbfs - dbfs(rms)) / 20.0)
    y = _CEILING * np.tanh(y / _CEILING)

    out = out_dir / f"loud_{src.stem}.wav"
    sf.write(str(out), y.astype(np.float32), sr, subtype="PCM_16")
    return out


def pick(clips: list[Path], args: argparse.Namespace) -> Path:
    if args.path:
        return Path(args.path)
    if args.index is not None:
        return clips[args.index]
    return random.choice(clips)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=Path("configs/station_pi4.yaml"))
    ap.add_argument("--speaker", choices=("config", "laptop"), default="config",
                    help="'laptop' plays through this machine's default output")
    ap.add_argument("--path", type=str, default=None, help="explicit WAV to play")
    ap.add_argument("--index", type=int, default=None, help="index into the seed pool")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--loop", type=int, default=1, help="plays; 0 = until Ctrl+C")
    ap.add_argument("--target-rms", type=float, default=-14.0,
                    help="loudness target in dBFS before limiting (default -14)")
    ap.add_argument("--gentle", action="store_true",
                    help="peak-safe boost only: quieter, but no soft limiting")
    args = ap.parse_args()

    # Driver warnings (missing device, uncalibrated amp) are diagnostics, not demo.
    logging.disable(logging.WARNING)

    clips = pool_clips()
    if args.path and not Path(args.path).exists():
        print(f"Error: {args.path} not found")
        return 1
    if not args.path and not clips:
        print("Error: no WAVs in datasets/seed_pool and no --path given")
        return 1
    if args.index is not None and not 0 <= args.index < len(clips):
        print(f"Error: --index must be 0..{len(clips) - 1}")
        return 1

    cfg = PlatformConfig.load(args.config)
    if args.speaker == "laptop":
        cfg = cfg.merge({"hardware": {"speaker": {
            "backend": "laptop", "device": None, "blocking": True, "amp_enable_pin": None,
        }}})

    try:
        speaker = build_speaker(cfg)
    except Exception as exc:
        print(f"Error: speaker unavailable ({exc})")
        return 1

    scratch = Path(tempfile.mkdtemp(prefix="reef_play_"))
    print(f"Playing reef soundscape ({args.seconds:.0f}s) — Ctrl+C to stop")
    try:
        i = 0
        while args.loop == 0 or i < args.loop:
            src = pick(clips, args)
            if args.gentle:
                play_path, _ = peak_safe_boost(src, args.target_rms, scratch)
            else:
                play_path = render_loud(src, args.target_rms, scratch)
            speaker.play(play_path, 1.0, args.seconds)
            speaker.wait()
            play_path.unlink(missing_ok=True)
            i += 1
    except KeyboardInterrupt:
        speaker.stop()
    except Exception as exc:
        print(f"Error: playback failed ({exc})")
        return 1
    finally:
        # Always release the amp enable line so the projector is never left driving.
        getattr(speaker, "close", lambda: None)()
        for f in scratch.glob("*.wav"):
            f.unlink(missing_ok=True)
        scratch.rmdir()

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
