"""Audible demo: play a reef soundscape through the laptop speakers.

Runs ONE restoration cycle with the thresholds forced so the reef is always
eligible, then broadcasts the chosen soundscape through the host's default
output device (the laptop speakers) via the LaptopSpeaker driver. Use this to
*hear* what the platform would play — it is a demo, not a biological result.

Note: a normal `run_station_cycle.py --speaker laptop` only plays when a reef
looks degraded (health < 60) and boat noise is low; with healthy sample audio
it correctly stays silent. This script removes those gates for the demo only.

Examples
--------
    .\\.venv\\Scripts\\python.exe scripts\\play_demo.py
    .\\.venv\\Scripts\\python.exe scripts\\play_demo.py --seconds 5
    .\\.venv\\Scripts\\python.exe scripts\\play_demo.py --cycles 3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import DecisionThresholds, PlatformConfig, PlaybackCaps  # noqa: E402
from reef_ai.station import build_station  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=float, default=3.0,
                    help="length of each audible playback (default: 3)")
    ap.add_argument("--cycles", type=int, default=1, help="number of cycles to play")
    args = ap.parse_args()

    cfg = PlatformConfig(
        speaker_backend="laptop",
        speaker_blocking=True,  # wait for each clip so the demo is audible in order
        thresholds=DecisionThresholds(
            health_score_max_for_playback=100.0,  # always eligible
            control_fraction=0.0,                  # never a silent control
            cooldown_s=0.0,                        # no wait between plays
        ),
        playback=PlaybackCaps(default_duration_s=args.seconds, max_duration_s=args.seconds),
    )

    station = build_station(cfg)
    print(f"speaker driver : {type(station.controller.speaker).__name__}")
    print(f"sound library  : {station.library.count()} soundscapes")
    print(f"playing {args.cycles} cycle(s) x {args.seconds:.0f}s through the laptop speakers …\n")

    for i in range(args.cycles):
        out = station.runner.run_cycle(now_hour=6)
        print(f"[{i + 1}/{args.cycles}] {out['decision_reason']}")

    print("\nDone. If you heard nothing, check the system volume and that the "
          "laptop speakers are the default Windows output device.")


if __name__ == "__main__":
    main()
