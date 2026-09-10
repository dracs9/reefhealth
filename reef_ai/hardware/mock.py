"""Simulation-first mock drivers.

These let the entire platform run end-to-end on a dev machine with no physical
hardware. Crucially, ``MockHydrophone`` serves *real* labeled reef recordings
as "captures" — so the assessment stage sees genuine audio, and any before/after
variation is honest file-to-file variation, NOT a fabricated biological effect.

The mocks implement the same Protocols as the real drivers, including
``last_capture`` / ``wait`` / ``is_playing``, and are held to the same
conformance suite (``tests/reef_ai/test_hardware_contract.py``).
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from reef_ai.hardware.calibration import amplitude_to_dbfs
from reef_ai.hardware.interfaces import CaptureMeta, EnvReading, PlaybackHandle


class MockHydrophone:
    """Serves real WAVs from a pool directory as successive captures.

    Draws recordings in a seeded, shuffled, round-robin order so baseline and
    post captures differ (honest variation), never a manufactured "recovery".

    It cannot honour ``seconds`` or ``sample_rate`` — it returns whole
    pre-existing files — so ``last_capture()`` reports the file's real duration
    and rate, and always ``calibrated=False``.
    """

    def __init__(
        self,
        pool_dir: Path,
        seed: int = 1337,
        pattern: str = "*.wav",
    ) -> None:
        self.pool_dir = Path(pool_dir)
        self._pool = sorted(self.pool_dir.glob(pattern))
        if not self._pool:
            raise FileNotFoundError(
                f"MockHydrophone: no files matching {pattern!r} in {self.pool_dir}"
            )
        rng = random.Random(seed)
        rng.shuffle(self._pool)
        self._cursor = 0
        self._last: Optional[CaptureMeta] = None

    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        path = self._pool[self._cursor % len(self._pool)]
        self._cursor += 1
        self._last = self._describe(path, seconds)
        return path

    def last_capture(self) -> Optional[CaptureMeta]:
        return self._last

    def _describe(self, path: Path, requested_seconds: float) -> CaptureMeta:
        peak = rms = 0.0
        try:
            import numpy as np
            import soundfile as sf

            data, _sr = sf.read(str(path), dtype="float32", always_2d=True)
            if data.size:
                peak = float(np.max(np.abs(data)))
                rms = float(np.sqrt(np.mean(np.square(data, dtype="float64"))))
        except Exception:
            # A mock must not invent levels it could not read.
            pass
        return CaptureMeta(
            device=f"mock:{self.pool_dir.name}/{path.name}",
            requested_seconds=float(requested_seconds),
            peak_dbfs=amplitude_to_dbfs(peak),
            rms_dbfs=amplitude_to_dbfs(rms),
            calibrated=False,
        )


class MockSpeaker:
    """Logs playback and (optionally) plays locally via sounddevice.

    Emits nothing by default, so there is nothing to wait for: ``wait()``
    returns immediately and ``is_playing()`` is always False. ``ended_at`` is
    the *predicted* window end (``measured=False``) — the simulation is honest
    that no sound was made and no end time was observed.
    """

    # Nothing reaches the water, so the experiment loop skips the wait and the
    # settle delay after a simulated playback.
    emits_sound = False

    def __init__(self, audible: bool = False) -> None:
        self.audible = audible
        self.emits_sound = bool(audible)
        self.log: list[PlaybackHandle] = []
        self._stopped = False

    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        started = datetime.now(timezone.utc)
        if self.audible:
            self._play_local(Path(sound_path), volume, duration_s)
        ended = datetime.now(timezone.utc) + timedelta(seconds=duration_s)
        handle = PlaybackHandle(
            sound_path=Path(sound_path),
            volume=volume,
            duration_s=duration_s,
            started_at=started,
            ended_at=ended,
            requested_duration_s=duration_s,
            measured=False,
        )
        self.log.append(handle)
        return handle

    def stop(self) -> None:
        self._stopped = True
        if self.audible:
            try:
                import sounddevice as sd

                sd.stop()
            except Exception:
                pass

    def is_playing(self) -> bool:
        return False

    def wait(self, timeout: Optional[float] = None) -> None:
        """No-op: the mock emits nothing, so there is nothing to wait for."""
        return None

    def _play_local(self, sound_path: Path, volume: float, duration_s: float) -> None:
        try:
            import soundfile as sf
            import sounddevice as sd
        except Exception:
            return
        data, sr = sf.read(str(sound_path))
        n = int(min(duration_s, len(data) / sr) * sr)
        sd.play(data[:n] * float(volume), sr)


class MockSensorArray:
    """Synthetic environmental sensors with mild seeded noise + battery drain.

    SIMULATION ONLY. Every value here is invented; never run this driver under a
    non-mock hardware profile (the registry refuses to build it), or the
    ``environment`` table fills with plausible-looking fiction.
    """

    def __init__(
        self,
        seed: int = 1337,
        base_temperature_c: float = 28.5,
        base_depth_m: float = 6.0,
        gps_lat: Optional[float] = -5.0,
        gps_lon: Optional[float] = 119.3,
        battery_v: float = 12.6,
    ) -> None:
        self._rng = random.Random(seed)
        self.base_temperature_c = base_temperature_c
        self.base_depth_m = base_depth_m
        self.gps_lat = gps_lat
        self.gps_lon = gps_lon
        self._battery_v = battery_v

    def read(self) -> EnvReading:
        self._battery_v = max(10.5, self._battery_v - self._rng.uniform(0.0, 0.01))
        return EnvReading(
            temperature_c=round(self.base_temperature_c + self._rng.uniform(-0.4, 0.4), 3),
            depth_m=round(self.base_depth_m + self._rng.uniform(-0.2, 0.2), 3),
            gps_lat=self.gps_lat,
            gps_lon=self.gps_lon,
            battery_v=round(self._battery_v, 3),
        )
