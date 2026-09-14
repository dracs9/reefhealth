"""Watch the station's DS18B20 temperature probe in real time.

Reads through ``PiSensorArray`` — the same driver a deployment uses — so a
failed CRC or the probe's 85 C power-on error value shows up here as a missed
reading, exactly as it would be stored (NULL), never as a plausible number.

    python scripts/watch_temperature.py
    python scripts/watch_temperature.py --interval 5 --csv artifacts/temp_log.csv
    python scripts/watch_temperature.py --count 20

Ctrl+C stops it and prints a summary.

Note the DS18B20 itself takes ~750 ms per conversion at 12-bit resolution, so an
interval below about one second just means back-to-back reads.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig            # noqa: E402
from reef_ai.hardware.errors import HardwareError    # noqa: E402
from reef_ai.hardware.registry import build_sensors  # noqa: E402

# Width of the per-reading bar, spanning the min..max seen so far.
_BAR = 30


def bar(value: float, lo: float, hi: float) -> str:
    """Position of ``value`` within the observed range, so drift is visible."""
    if hi - lo < 1e-9:
        pos = _BAR // 2
    else:
        pos = round((value - lo) / (hi - lo) * (_BAR - 1))
    return "[" + "." * pos + "|" + "." * (_BAR - 1 - pos) + "]"


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=Path("configs/station_pi4.yaml"))
    ap.add_argument("--interval", type=float, default=2.0,
                    help="seconds between readings (default 2)")
    ap.add_argument("--count", type=int, default=0,
                    help="stop after N readings (default 0 = until Ctrl+C)")
    ap.add_argument("--csv", type=Path, default=None,
                    help="also append readings to this CSV file")
    args = ap.parse_args()

    cfg = PlatformConfig.load(args.config)
    try:
        sensors = build_sensors(cfg)
    except HardwareError as exc:
        print(f"FAILED to build sensors: {exc}")
        return 1

    driver = type(sensors).__name__
    probe = getattr(sensors, "probe_path", None)
    print(f"driver : {driver}")
    if driver.startswith("Mock"):
        print("         SIMULATED values — not a real probe (hardware.profile is mock)")
    elif probe is None:
        print("probe  : NOT FOUND — check the 4.7k pull-up, GPIO4 wiring, and")
        print("         dtoverlay=w1-gpio; every reading below will be missing")
    else:
        print(f"probe  : {probe}")
    print(f"every  : {args.interval:g}s" + (f", {args.count} readings" if args.count else
                                              ", Ctrl+C to stop"))

    writer = fh = None
    if args.csv is not None:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        new = not args.csv.exists()
        fh = open(args.csv, "a", newline="", encoding="utf-8")
        writer = csv.writer(fh)
        if new:
            writer.writerow(["utc", "temperature_c"])
        print(f"csv    : {args.csv}")

    print(f"\n{'time (UTC)':<10}  {'temp C':>8}  {'delta':>7}  range so far")
    values: list[float] = []
    missed = 0
    last = None
    n = 0
    t_start = time.monotonic()
    try:
        while not args.count or n < args.count:
            tick = time.monotonic()
            now = datetime.now(timezone.utc)
            temp = sensors.read().temperature_c
            n += 1

            if writer is not None:
                writer.writerow([now.isoformat(timespec="seconds"),
                                 "" if temp is None else f"{temp:.3f}"])
                fh.flush()

            if temp is None:
                missed += 1
                print(f"{now:%H:%M:%S}  {'--':>8}  {'':>7}  missed reading "
                      "(probe absent, CRC fail, or 85 C error value)")
            else:
                values.append(temp)
                delta = "" if last is None else f"{temp - last:+.3f}"
                print(f"{now:%H:%M:%S}  {temp:>8.3f}  {delta:>7}  "
                      f"{bar(temp, min(values), max(values))}")
                last = temp

            if not args.count or n < args.count:
                time.sleep(max(0.0, args.interval - (time.monotonic() - tick)))
    except KeyboardInterrupt:
        print()
    finally:
        if fh is not None:
            fh.close()

    elapsed = time.monotonic() - t_start
    print(f"\n{n} readings over {elapsed:.0f}s, {missed} missed")
    if values:
        mean = sum(values) / len(values)
        print(f"min {min(values):.3f} C   max {max(values):.3f} C   "
              f"mean {mean:.3f} C   spread {max(values) - min(values):.3f} C")
    return 0 if values or not n else 1


if __name__ == "__main__":
    raise SystemExit(main())
