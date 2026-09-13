"""Run one (or more) autonomous reef-restoration experiment cycles.

Simulation-first: uses mock hardware (MockHydrophone serves real reef WAVs).
By default uses the fast, TF-free heuristic assessor; pass ``--backend pipeline``
to use the validated ReefHealthPipeline (loads TensorFlow + SurfPerch).

Examples
--------
    .\\.venv\\Scripts\\python.exe scripts\\run_station_cycle.py
    .\\.venv\\Scripts\\python.exe scripts\\run_station_cycle.py --cycles 3
    .\\.venv\\Scripts\\python.exe scripts\\run_station_cycle.py --backend pipeline
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig          # noqa: E402
from reef_ai.station import build_station           # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cycles", type=int, default=1, help="number of cycles to run")
    # default None, not "heuristic": with --config, an unconditional value here
    # would silently clobber a YAML that asks for the validated pipeline.
    ap.add_argument("--backend", choices=["heuristic", "pipeline"], default=None,
                    help="assessor backend (default: heuristic, or whatever --config sets)")
    ap.add_argument("--hour", type=int, default=None, help="override local hour (0-23)")
    ap.add_argument("--speaker", choices=["mock", "laptop"], default="mock",
                    help="'laptop' emits playback audibly through the local speakers")
    ap.add_argument("--speaker-blocking", action="store_true",
                    help="with --speaker laptop, wait for each playback to finish")
    ap.add_argument("--config", type=Path, default=None,
                    help="YAML config (e.g. configs/station_pi4.yaml for real hardware)")
    args = ap.parse_args()

    if args.config is not None:
        # The file owns the hardware block; only explicitly-passed CLI flags
        # override it, so --speaker cannot silently mute a real rig.
        overrides: dict = {}
        if args.backend is not None:
            overrides["assessor_backend"] = args.backend
        if args.speaker != "mock":
            overrides["speaker_backend"] = args.speaker
        if args.speaker_blocking:
            overrides["speaker_blocking"] = True
        cfg = PlatformConfig.load(args.config).merge(overrides)
    else:
        cfg = PlatformConfig(
            assessor_backend=args.backend or "heuristic",
            speaker_backend=args.speaker,
            speaker_blocking=args.speaker_blocking,
        )

    station = build_station(cfg)
    print(f"Station '{cfg.deployment_id}' | backend={cfg.assessor_backend} | "
          f"hardware={cfg.hardware.profile} | sounds={station.library.count()}\n")

    for i in range(args.cycles):
        out = station.runner.run_cycle(now_hour=args.hour)
        print(f"===== CYCLE {i + 1}/{args.cycles} (experiment {out['experiment_id']}) =====")
        print(f"decision: {out['decision_reason']}")
        print(f"assessment validated: {out['validated_assessment']} "
              f"({out['model_version']})")
        print(out["report"])
        print()


if __name__ == "__main__":
    main()
