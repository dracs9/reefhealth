"""Real capture driver for a USB hydrophone / USB audio input.

Replaces ``MockHydrophone``, which ignores ``seconds`` and ``sample_rate`` and
returns a pre-existing file from a pool. This driver actually records, and —
just as important — reports what went wrong when it does:

* **Clipping.** An over-driven capture silently corrupts every downstream
  acoustic index. The clipped sample fraction is measured and persisted.
* **Dropped frames.** PortAudio input overflows leave gaps that read as
  transients. Overflow flags are counted per block, not swallowed.
* **Silence.** A dead preamp and a quiet reef look identical in the numbers, so
  a below-floor peak is flagged rather than treated as data (or as an error —
  a genuinely quiet reef is legitimate).
* **Device absence.** Raises ``HardwareError``; never returns a stale file.

Calibration constants are attached to every capture so the recording row stays
interpretable after a hardware change. When they are absent the levels are
plain dBFS and ``calibrated`` is False — see ``reef_ai.hardware.calibration``.

``sounddevice``/``soundfile`` are imported at construction so the package still
imports on a machine with no audio backend.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

import numpy as np

from reef_ai.config import DEFAULT_CAPTURE_DIR, HydrophoneConfig
from reef_ai.hardware.calibration import (
    amplitude_to_dbfs,
    dbfs_to_spl,
    is_capture_calibrated,
)
from reef_ai.hardware.errors import HardwareError
from reef_ai.hardware.interfaces import CaptureMeta

logger = logging.getLogger("reef_ai.hardware.usb_hydrophone")

# Let PortAudio choose the block size. Do NOT pin this to a fixed value.
#
# Measured on a Pi 4 with a full-speed (USB 1.1) audio interface, which delivers
# 1 ms isochronous packets: forcing 4096 frames makes PortAudio aggregate ~85 ms
# of packets into a period the hardware cannot produce natively, so ALSA
# rebuffers and delivers in bursts — blocks arrived up to 266 ms apart against an
# 85 ms expectation and the ring overflowed on every capture. At 0 the period
# matches what the device actually does (~8.7 ms, worst-case jitter ~17 ms) and
# captures are clean. scripts/diagnose_capture.py reproduces the comparison.
_BLOCKSIZE = 0

# Frames delivered and thrown away before the recording proper starts. PortAudio
# begins filling its ring buffer the moment the stream opens, and a USB preamp
# needs a moment to settle. These frames are discarded rather than written, so an
# overflow here is not a gap in the recording; counting it as one would report a
# fault on every capture and make the real flag meaningless. Counted in frames,
# not callbacks, because with _BLOCKSIZE = 0 the block size is device-chosen.
_PREROLL_FRAMES = 8192

# Slack on top of the requested duration before a capture is called stalled.
_STALL_GRACE_S = 5.0


class UsbHydrophone:
    """Record from a named/indexed USB capture device.

    Parameters
    ----------
    cfg:
        Device selection, digital gain, output directory and calibration
        constants. See :class:`reef_ai.config.HydrophoneConfig`.
    prefix:
        Filename prefix for written captures (usually the deployment id).
    """

    def __init__(self, cfg: Optional[HydrophoneConfig] = None, prefix: str = "capture") -> None:
        try:
            import sounddevice as sd
            import soundfile as sf
        except Exception as exc:  # pragma: no cover - depends on host audio stack
            raise HardwareError(f"UsbHydrophone: audio backend unavailable ({exc})") from exc

        self._sd = sd
        self._sf = sf
        self.cfg = cfg or HydrophoneConfig()
        self.prefix = prefix
        self.capture_dir = Path(self.cfg.capture_dir or DEFAULT_CAPTURE_DIR)
        self.capture_dir.mkdir(parents=True, exist_ok=True)
        self._last: Optional[CaptureMeta] = None

        # Fail at construction, not hours into a deployment.
        self.device_name = self._resolve_device()

    # -- Hydrophone protocol -------------------------------------------------
    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        if seconds <= 0:
            raise ValueError(f"capture(seconds={seconds!r}): must be positive")
        rate = int(sample_rate or self.cfg.sample_rate)
        self._check_rate(rate)

        audio, dropped = self._record(seconds, rate)
        audio = self._apply_gain(audio)

        path = self._write(audio, rate)
        self._last = self._describe(audio, seconds, dropped)
        self._warn_on_problems(self._last, path)
        return path

    def last_capture(self) -> Optional[CaptureMeta]:
        return self._last

    def selftest(self, seconds: float = 1.0) -> CaptureMeta:
        """Capture briefly and return the metadata, without keeping the file."""
        path = self.capture(seconds, self.cfg.sample_rate)
        try:
            Path(path).unlink()
        except OSError:
            pass
        assert self._last is not None
        return self._last

    # -- internals -----------------------------------------------------------
    def _resolve_device(self) -> str:
        """Validate the configured device exists and return its name."""
        device: Union[int, str, None] = self.cfg.device
        try:
            info = self._sd.query_devices(device, "input")
        except Exception as exc:
            available = self._input_device_names()
            raise HardwareError(
                f"UsbHydrophone: input device {device!r} not available ({exc}). "
                f"Inputs seen: {available or 'none'}"
            ) from exc
        if int(info.get("max_input_channels", 0)) < self.cfg.channels:
            raise HardwareError(
                f"UsbHydrophone: device {info.get('name')!r} offers "
                f"{info.get('max_input_channels')} input channel(s), "
                f"config asks for {self.cfg.channels}"
            )
        return str(info.get("name", device))

    def _input_device_names(self) -> list[str]:
        try:
            return [
                f"{i}:{d['name']}"
                for i, d in enumerate(self._sd.query_devices())
                if int(d.get("max_input_channels", 0)) > 0
            ]
        except Exception:  # pragma: no cover - diagnostics only
            return []

    def _check_rate(self, rate: int) -> None:
        """Refuse a rate the device cannot deliver, rather than silently using another."""
        try:
            self._sd.check_input_settings(
                device=self.cfg.device,
                channels=self.cfg.channels,
                samplerate=rate,
                dtype="float32",
            )
        except Exception as exc:
            raise HardwareError(
                f"UsbHydrophone: device {self.device_name!r} cannot capture at "
                f"{rate} Hz with {self.cfg.channels} channel(s) ({exc}). "
                "Set hardware.hydrophone.sample_rate to a supported rate."
            ) from exc

    def _record(self, seconds: float, rate: int) -> tuple[np.ndarray, int]:
        """Record via a callback InputStream, counting PortAudio overflow flags.

        The capture runs in PortAudio's own thread rather than a Python
        ``stream.read()`` loop. A read loop puts the interpreter on the critical
        path — every block waits on the GIL and a CFFI round trip — and on a Pi 4
        with a USB interface that intermittently loses the race with the device,
        producing mid-recording gaps. The callback only copies a buffer and
        appends it, so the only work between blocks is a memcpy.
        """
        target = int(round(seconds * rate))
        blocks: list[np.ndarray] = []
        state = {"collected": 0, "dropped": 0, "preroll": _PREROLL_FRAMES}
        done = threading.Event()

        def on_audio(indata, frames, _time, status) -> None:
            # Pre-roll: swallowed, and its overflows with it (see _PREROLL_FRAMES).
            if state["preroll"] > 0:
                state["preroll"] -= frames
                return
            if status.input_overflow:
                # PortAudio does not say how many frames were lost; count the
                # block conservatively so the loss is never reported as zero.
                state["dropped"] += frames
            remaining = target - state["collected"]
            if remaining > 0:
                # .copy() is required: indata is a view on a buffer PortAudio
                # reuses for the next block.
                blocks.append(np.asarray(indata[:remaining], dtype="float32").copy())
                state["collected"] += min(frames, remaining)
            if state["collected"] >= target:
                raise self._sd.CallbackStop

        try:
            with self._sd.InputStream(
                samplerate=rate,
                channels=self.cfg.channels,
                dtype="float32",
                device=self.cfg.device,
                blocksize=_BLOCKSIZE,
                # A generous ring buffer. The default is the smallest ALSA will
                # grant, which leaves no slack when the USB bus is shared.
                latency="high",
                callback=on_audio,
                finished_callback=done.set,
            ):
                # Bounded wait: a device that stops delivering must raise, not
                # hang a field station forever.
                budget = seconds + _PREROLL_FRAMES / float(rate) + _STALL_GRACE_S
                if not done.wait(timeout=budget):
                    raise HardwareError(
                        f"UsbHydrophone: {self.device_name!r} delivered "
                        f"{state['collected']}/{target} frames in {budget:.1f}s "
                        "then stalled"
                    )
        except HardwareError:
            raise
        except Exception as exc:
            raise HardwareError(
                f"UsbHydrophone: capture failed on {self.device_name!r} ({exc})"
            ) from exc

        if not blocks:
            raise HardwareError(f"UsbHydrophone: no audio read from {self.device_name!r}")
        return np.concatenate(blocks, axis=0), int(state["dropped"])

    def _apply_gain(self, audio: np.ndarray) -> np.ndarray:
        if not self.cfg.gain_db:
            return audio
        return audio * np.float32(10.0 ** (self.cfg.gain_db / 20.0))

    def _write(self, audio: np.ndarray, rate: int) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = self.capture_dir / f"{self.prefix}_{stamp}.wav"
        self._sf.write(str(path), audio, rate, subtype=self.cfg.subtype)
        return path

    def _describe(self, audio: np.ndarray, seconds: float, dropped: int) -> CaptureMeta:
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        rms = (
            float(np.sqrt(np.mean(np.square(audio, dtype="float64"))))
            if audio.size
            else 0.0
        )
        peak_dbfs = amplitude_to_dbfs(peak)
        rms_dbfs = amplitude_to_dbfs(rms)
        clipped = (
            float(np.count_nonzero(np.abs(audio) >= self.cfg.clip_threshold) / audio.size)
            if audio.size
            else 0.0
        )
        calibrated = is_capture_calibrated(
            self.cfg.sensitivity_db_re_1v_per_upa, self.cfg.full_scale_v
        )
        return CaptureMeta(
            device=self.device_name,
            requested_seconds=float(seconds),
            gain_db=float(self.cfg.gain_db),
            peak_dbfs=peak_dbfs,
            rms_dbfs=rms_dbfs,
            clipped_fraction=clipped,
            dropped_frames=int(dropped),
            silent=peak_dbfs < self.cfg.silence_dbfs,
            calibrated=calibrated,
            spl_db_re_1upa=dbfs_to_spl(
                rms_dbfs,
                self.cfg.sensitivity_db_re_1v_per_upa,
                self.cfg.system_gain_db,
                self.cfg.full_scale_v,
            ),
            sensitivity_db_re_1v_per_upa=self.cfg.sensitivity_db_re_1v_per_upa,
            system_gain_db=float(self.cfg.system_gain_db),
            full_scale_v=self.cfg.full_scale_v,
        )

    @staticmethod
    def _warn_on_problems(meta: CaptureMeta, path: Path) -> None:
        if meta.clipped_fraction > 0:
            logger.warning(
                "capture %s: %.4f%% of samples clipped (peak %.1f dBFS) — reduce preamp gain; "
                "acoustic indices from this file are unreliable",
                path.name,
                meta.clipped_fraction * 100.0,
                meta.peak_dbfs,
            )
        if meta.dropped_frames:
            logger.warning(
                "capture %s: >=%d frames dropped to input overflow — gaps read as transients",
                path.name,
                meta.dropped_frames,
            )
        if meta.silent:
            logger.warning(
                "capture %s: peak %.1f dBFS is below the silence floor — check the "
                "hydrophone and preamp are powered",
                path.name,
                meta.peak_dbfs,
            )
