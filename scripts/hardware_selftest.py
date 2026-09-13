"""Verify the physical station before it goes in the water.

Run this on the Pi first, and again on deck before every deployment. It builds
the drivers from a config, exercises each one, and prints what it actually
observed — not what the config claims.

    python scripts/hardware_selftest.py --config configs/station_pi4.yaml

Exits non-zero if any device that the config says should exist did not work, so
it can gate a deployment script or a systemd start.

Checks, in order:
  1. Resolved hardware profile + whether calibration constants are set.
  2. Audio devices visible to PortAudio (indices and names).
  3. A real capture: sample rate, peak/RMS dBFS, clipping, dropped frames.
  4. A test tone through the projector, exercising the amp-enable line, with
     the measured emission duration.
  5. Every sensor, naming which fields came back None and why.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import wave
from datetime import datetime, timezone
from math import pi, sin
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reef_ai.config import PlatformConfig                        # noqa: E402
from reef_ai.hardware.errors import HardwareError                # noqa: E402
from reef_ai.hardware.registry import (                          # noqa: E402
    build_hydrophone,
    build_sensors,
    build_speaker,
    is_simulation,
    resolve_speaker_backend,
)

OK = "PASS"
BAD = "FAIL"
SKIP = "SKIP"
WARN = "WARN"


class Report:
    """Collects per-check outcomes; any FAIL sets the exit code."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, status: str, check: str, detail: str = "") -> None:
        self.rows.append((status, check, detail))
        print(f"  [{status}] {check}" + (f" — {detail}" if detail else ""))

    @property
    def failed(self) -> bool:
        return any(status == BAD for status, _, _ in self.rows)

    def summary(self) -> str:
        counts: dict[str, int] = {}
        for status, _, _ in self.rows:
            counts[status] = counts.get(status, 0) + 1
        return " ".join(f"{k}={v}" for k, v in sorted(counts.items()))


def section(title: str) -> None:
    print(f"\n{title}\n{'-' * len(title)}")


# --- 1. config ------------------------------------------------------------
def check_config(cfg: PlatformConfig, rep: Report) -> None:
    section("1. Configuration")
    hw = cfg.hardware
    print(f"  deployment      : {cfg.deployment_id} @ {cfg.site_name}")
    print(f"  hardware profile: {hw.profile}")
    print(f"  assessor backend: {cfg.assessor_backend}")
    print(f"  drivers         : hydrophone={hw.hydrophone.backend} "
          f"speaker={resolve_speaker_backend(cfg)} sensors={hw.sensors.backend}")
    print(f"  settle delay    : {hw.settle_s}s")

    if hw.profile == "mock":
        rep.add(WARN, "hardware profile is 'mock'",
                "field data would be labelled as simulation; set hardware.profile")
    else:
        rep.add(OK, f"hardware profile '{hw.profile}'")

    hyd = hw.hydrophone
    if hyd.sensitivity_db_re_1v_per_upa is None or hyd.full_scale_v is None:
        rep.add(WARN, "hydrophone uncalibrated",
                "levels are dBFS; recordings stored with calibrated=0 (see docs/CALIBRATION.md)")
    else:
        rep.add(OK, "hydrophone calibrated",
                f"M={hyd.sensitivity_db_re_1v_per_upa} dB re 1V/uPa, "
                f"gain={hyd.system_gain_db} dB, FS={hyd.full_scale_v} V")

    spk = hw.speaker
    if spk.calibration_spl_db_at_1m is None:
        rep.add(WARN, "projector uncalibrated",
                "playback caps limit digital gain only, NOT emitted sound pressure")
    else:
        rep.add(OK, "projector calibrated",
                f"{spk.calibration_spl_db_at_1m} dB re 1uPa @1m at gain {spk.calibration_gain}")

    if cfg.assessor_backend != "pipeline" and hw.profile != "mock":
        rep.add(WARN, "assessor backend is not 'pipeline'",
                f"'{cfg.assessor_backend}' is not a validated health model")


# --- 2. audio devices -----------------------------------------------------
def check_devices(rep: Report) -> None:
    section("2. Audio devices")
    try:
        import sounddevice as sd
    except Exception as exc:
        rep.add(BAD, "PortAudio available", str(exc))
        return

    try:
        devices = sd.query_devices()
    except Exception as exc:
        rep.add(BAD, "query audio devices", str(exc))
        return

    inputs = outputs = 0
    for i, dev in enumerate(devices):
        ins = int(dev.get("max_input_channels", 0))
        outs = int(dev.get("max_output_channels", 0))
        inputs += ins > 0
        outputs += outs > 0
        role = ("in" if ins else "") + ("/out" if outs else "")
        print(f"  {i:>3}  {dev.get('name', '?')}  ({role or 'none'}, "
              f"{int(dev.get('default_samplerate', 0))} Hz)")

    rep.add(OK if inputs else BAD, f"{inputs} input device(s)")
    rep.add(OK if outputs else BAD, f"{outputs} output device(s)")


# --- 3. capture -----------------------------------------------------------
def check_capture(cfg: PlatformConfig, rep: Report, seconds: float) -> None:
    section("3. Hydrophone capture")
    try:
        hydrophone = build_hydrophone(cfg)
    except HardwareError as exc:
        rep.add(BAD, "build hydrophone", str(exc))
        return

    driver = type(hydrophone).__name__
    try:
        path = hydrophone.capture(seconds, cfg.hardware.hydrophone.sample_rate)
    except Exception as exc:
        rep.add(BAD, f"capture {seconds}s via {driver}", str(exc))
        return

    rep.add(OK, f"captured {seconds}s via {driver}", str(path))

    try:
        import soundfile as sf

        info = sf.info(str(path))
        actual = info.frames / info.samplerate
        print(f"  file            : {info.samplerate} Hz, {info.channels} ch, {actual:.2f}s")
        want = cfg.hardware.hydrophone.sample_rate

        # The mock serves whole pre-existing files, so it cannot honour the
        # requested rate or length. That is a documented limitation of
        # simulation, not a hardware fault.
        if is_simulation(cfg):
            rep.add(SKIP, "sample rate / duration",
                    "mock driver returns whole pooled files")
        else:
            if info.samplerate != want:
                rep.add(BAD, "sample rate matches config",
                        f"got {info.samplerate} Hz, config asks {want} Hz")
            else:
                rep.add(OK, f"sample rate {info.samplerate} Hz")
            if abs(actual - seconds) > max(0.25, 0.05 * seconds):
                rep.add(BAD, "duration matches request",
                        f"got {actual:.2f}s, asked {seconds:.2f}s")
            else:
                rep.add(OK, f"duration {actual:.2f}s")
    except Exception as exc:
        rep.add(BAD, "probe captured file", str(exc))

    meta = hydrophone.last_capture()
    if meta is None:
        rep.add(WARN, "driver reports capture metadata", "none available")
        return

    print(f"  device          : {meta.device}")
    print(f"  level           : peak {meta.peak_dbfs:.1f} dBFS, rms {meta.rms_dbfs:.1f} dBFS")
    print(f"  gain applied    : {meta.gain_db:.1f} dB")
    print(f"  SPL             : "
          f"{f'{meta.spl_db_re_1upa:.1f} dB re 1uPa' if meta.spl_db_re_1upa is not None else 'unavailable (uncalibrated)'}")

    if meta.clipped_fraction > 0:
        rep.add(BAD, "no clipping",
                f"{meta.clipped_fraction * 100:.3f}% of samples clipped — reduce preamp gain")
    else:
        rep.add(OK, "no clipping")

    if meta.dropped_frames:
        rep.add(BAD, "no dropped frames", f">={meta.dropped_frames} frames lost to overflow")
    else:
        rep.add(OK, "no dropped frames")

    if meta.silent:
        rep.add(BAD, "signal present",
                f"peak {meta.peak_dbfs:.1f} dBFS below the silence floor — "
                "check the hydrophone and preamp are powered")
    else:
        rep.add(OK, "signal present", f"peak {meta.peak_dbfs:.1f} dBFS")


# --- 4. playback ----------------------------------------------------------
def _write_tone(path: Path, seconds: float, freq: float = 1000.0, rate: int = 32000) -> None:
    """Write a short sine tone as 16-bit PCM (no numpy/soundfile needed)."""
    amplitude = 0.25
    frames = bytearray()
    for n in range(int(seconds * rate)):
        value = int(amplitude * 32767 * sin(2 * pi * freq * n / rate))
        frames += value.to_bytes(2, "little", signed=True)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(bytes(frames))


def check_playback(cfg: PlatformConfig, rep: Report, seconds: float, volume: float) -> None:
    section("4. Speaker / amplifier")
    backend = resolve_speaker_backend(cfg)
    try:
        speaker = build_speaker(cfg)
    except HardwareError as exc:
        rep.add(BAD, "build speaker", str(exc))
        return

    driver = type(speaker).__name__
    if not getattr(speaker, "emits_sound", True):
        rep.add(SKIP, f"playback via {driver}", "driver emits no sound (simulation)")
        return

    amp = getattr(speaker, "amp", None)
    if amp is None and backend == "i2s":
        rep.add(WARN, "amplifier mute line",
                "no amp_enable_pin configured — the amp cannot be muted on fault")
    elif amp is not None:
        rep.add(OK if not amp.is_enabled() else BAD, "amp muted before playback",
                f"BCM pin {amp.pin}")

    tmp = Path(tempfile.gettempdir()) / "reef_ai_selftest_tone.wav"
    try:
        _write_tone(tmp, seconds)
    except Exception as exc:
        rep.add(BAD, "generate test tone", str(exc))
        return

    print(f"  emitting a {seconds:.1f}s 1 kHz tone at volume {volume} — listen for it")
    try:
        handle = speaker.play(tmp, volume, seconds)
        speaker.wait()
    except Exception as exc:
        rep.add(BAD, f"playback via {driver}", str(exc))
        _close(speaker)
        return
    finally:
        tmp.unlink(missing_ok=True)

    emitted = (handle.ended_at - handle.started_at).total_seconds()
    print(f"  requested       : {handle.requested_duration_s:.2f}s")
    print(f"  emitted         : {emitted:.2f}s ({'measured' if handle.measured else 'PREDICTED'})")

    if not handle.measured:
        rep.add(WARN, "playback end time measured",
                "driver is non-blocking; end time is a prediction, so the post "
                "capture may overlap the stimulus")
    elif abs(emitted - seconds) > max(0.5, 0.25 * seconds):
        rep.add(BAD, "emitted duration matches request",
                f"{emitted:.2f}s vs {seconds:.2f}s")
    else:
        rep.add(OK, f"emitted {emitted:.2f}s (measured)")

    predicted = getattr(speaker, "predicted_spl_db", lambda _v: None)(volume)
    print(f"  emitted SPL     : "
          f"{f'~{predicted:.1f} dB re 1uPa @1m' if predicted is not None else 'unknown (uncalibrated)'}")

    if amp is not None:
        rep.add(OK if not amp.is_enabled() else BAD, "amp muted after playback",
                f"BCM pin {amp.pin}")

    _close(speaker)


def _close(speaker: object) -> None:
    closer = getattr(speaker, "close", None)
    if closer is not None:
        try:
            closer()
        except Exception:
            pass


# --- 5. sensors -----------------------------------------------------------
def check_sensors(cfg: PlatformConfig, rep: Report) -> None:
    section("5. Sensors")
    try:
        sensors = build_sensors(cfg)
    except HardwareError as exc:
        rep.add(BAD, "build sensors", str(exc))
        return

    driver = type(sensors).__name__
    try:
        reading = sensors.read()
    except Exception as exc:
        rep.add(BAD, f"read sensors via {driver}", str(exc))
        return

    fields = {
        "temperature_c": reading.temperature_c,
        "depth_m": reading.depth_m,
        "gps_lat": reading.gps_lat,
        "gps_lon": reading.gps_lon,
        "battery_v": reading.battery_v,
    }
    for name, value in fields.items():
        print(f"  {name:<15}: {value if value is not None else 'None (no sensor / read failed)'}")

    # Only the DS18B20 is on this build; the rest are expected to be None.
    if is_simulation(cfg):
        rep.add(SKIP, "sensor values", "mock driver — every value above is synthetic")
        return
    if reading.temperature_c is None:
        rep.add(BAD, "DS18B20 temperature",
                "no reading — check wiring, the 4.7k pull-up, and dtoverlay=w1-gpio")
    else:
        rep.add(OK, "DS18B20 temperature", f"{reading.temperature_c} C")

    absent = [n for n in ("depth_m", "gps_lat", "gps_lon", "battery_v") if fields[n] is None]
    if absent:
        rep.add(OK, "absent sensors reported as None", ", ".join(absent))


# --- main -----------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=None,
                    help="station YAML (e.g. configs/station_pi4.yaml)")
    ap.add_argument("--capture-seconds", type=float, default=3.0)
    ap.add_argument("--tone-seconds", type=float, default=1.0)
    ap.add_argument("--tone-volume", type=float, default=0.2,
                    help="digital gain for the test tone (keep it low in air)")
    ap.add_argument("--skip-playback", action="store_true",
                    help="do not emit a test tone (e.g. unit already in the water)")
    args = ap.parse_args()

    cfg = PlatformConfig.load(args.config)
    rep = Report()

    print(f"reef_ai hardware selftest — {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print(f"config: {args.config or '(defaults)'}")

    check_config(cfg, rep)
    check_devices(rep)
    check_capture(cfg, rep, args.capture_seconds)
    if args.skip_playback:
        section("4. Speaker / amplifier")
        rep.add(SKIP, "playback", "--skip-playback")
    else:
        check_playback(cfg, rep, args.tone_seconds, args.tone_volume)
    check_sensors(cfg, rep)

    section("Summary")
    print(f"  {rep.summary()}")
    if rep.failed:
        print("\n  NOT READY — resolve the FAIL items above before deploying.")
        return 1
    print("\n  Ready. Note any WARN items: they do not block a run, but they do "
          "limit what the data can support.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
