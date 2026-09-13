"""Locate the source of input overflows on a station's capture device.

``hardware_selftest.py`` reports *that* frames were dropped. This reports *why*:
it runs a matrix of PortAudio settings and an ALSA-level control, and prints
which blocks overflowed and how late each callback arrived.

    python scripts/diagnose_capture.py --config configs/station_pi4.yaml

Read the output like this:

* **arecord overruns too** -> the problem is below PortAudio (USB bus, power,
  IRQ latency, the interface itself). No amount of tuning this driver fixes it.
* **arecord clean, PortAudio overflows** -> a PortAudio/ALSA settings problem;
  the matrix says which combination survives.
* **Overflows only in the first blocks** -> stream-start artifact; the pre-roll
  in ``usb_hydrophone.py`` needs to be longer.
* **Overflows spread throughout** -> a genuine throughput failure.

This is a debugging tool, not part of a deployment. Delete it once the capture
path is clean.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig  # noqa: E402

SECONDS = 3.0


def arecord_control(seconds: float, rate: int, device: str = "hw:1,0") -> None:
    """ALSA-level control run. If this overruns, the fault is not in our code."""
    print(f"\n--- ALSA control: arecord -D {device} ---")
    if shutil.which("arecord") is None:
        print("  arecord not found — skipped")
        return
    out = Path("/tmp/reef_diag_arecord.wav")
    cmd = [
        "arecord", "-D", device, "-f", "S16_LE", "-r", str(rate),
        "-c", "1", "-d", str(int(seconds)), "-V", "mono", str(out),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds + 20)
    except subprocess.TimeoutExpired:
        print("  arecord TIMED OUT — the device stalled")
        return
    err = (proc.stderr or "") + (proc.stdout or "")
    overruns = err.lower().count("overrun")
    if overruns:
        print(f"  *** {overruns} overrun(s) reported by ALSA itself ***")
        for line in err.splitlines():
            if "overrun" in line.lower():
                print(f"    {line.strip()}")
    else:
        print("  clean — ALSA delivered the stream with no overruns")
    if proc.returncode != 0:
        print(f"  arecord exit {proc.returncode}: {err.strip()[:300]}")


def trial(sd, device, rate: int, channels: int, blocksize: int,
          latency, dtype: str, seconds: float) -> None:
    """One callback-mode capture; report overflow positions and callback lateness."""
    label = f"blocksize={blocksize or 'auto':<6} latency={str(latency):<7} dtype={dtype}"
    overflowed: list[int] = []
    gaps: list[float] = []
    n_blocks = 0
    target = int(seconds * rate)
    collected = 0
    seen_frames = 0
    done = threading.Event()
    last = [0.0]

    def cb(indata, frames, _t, status):
        nonlocal n_blocks, collected, seen_frames
        seen_frames = frames
        now = time.perf_counter()
        if last[0]:
            gaps.append(now - last[0])
        last[0] = now
        if status.input_overflow:
            overflowed.append(n_blocks)
        n_blocks += 1
        collected += frames
        if collected >= target:
            raise sd.CallbackStop

    try:
        with sd.InputStream(samplerate=rate, channels=channels, dtype=dtype,
                            device=device, blocksize=blocksize, latency=latency,
                            callback=cb, finished_callback=done.set):
            done.wait(timeout=seconds + 10)
    except Exception as exc:
        print(f"  {label}  ERROR: {exc}")
        return

    if not gaps:
        print(f"  {label}  no blocks delivered")
        return
    expected_ms = (blocksize or seen_frames or 1) / rate * 1000.0
    worst = max(gaps) * 1000.0
    where = "none"
    if overflowed:
        first_third = sum(1 for b in overflowed if b < n_blocks / 3)
        where = (f"{len(overflowed)}/{n_blocks} blocks "
                 f"({'front-loaded' if first_third == len(overflowed) else 'spread'}) "
                 f"at {overflowed[:12]}{'...' if len(overflowed) > 12 else ''}")
    print(f"  {label}  overflow: {where}")
    print(f"  {'':<{len(label)}}  callback gap: expected ~{expected_ms:.1f}ms, "
          f"worst {worst:.1f}ms")




def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--seconds", type=float, default=SECONDS)
    ap.add_argument("--alsa-device", default="hw:1,0",
                    help="raw ALSA name for the arecord control run")
    args = ap.parse_args()

    cfg = PlatformConfig.load(args.config)
    hp = cfg.hardware.hydrophone
    rate = cfg.capture.sample_rate
    print(f"device={hp.device!r}  rate={rate}  channels={hp.channels}  "
          f"seconds={args.seconds}")

    arecord_control(args.seconds, rate, args.alsa_device)

    import sounddevice as sd

    print("\n--- PortAudio matrix (callback mode) ---")
    for dtype in ("float32", "int16"):
        for latency in (None, "low", "high"):
            for blocksize in (0, 4096, 16384):
                trial(sd, hp.device, rate, hp.channels, blocksize,
                      latency, dtype, args.seconds)
    print("\nInterpretation: see the module docstring at the top of this file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
