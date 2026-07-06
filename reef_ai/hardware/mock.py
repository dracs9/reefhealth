"""Simulation-first mock drivers.

These let the entire platform run end-to-end on a dev machine with no physical
hardware. Crucially, ``MockHydrophone`` serves *real* labeled reef recordings
as "captures" — so the assessment stage sees genuine audio, and any before/after
variation is honest file-to-file variation, NOT a fabricated biological effect.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from reef_ai.hardware.interfaces import EnvReading, PlaybackHandle


class MockHydrophone:
    """Serves real WAVs from a pool directory as successive captures.

    Draws recordings in a seeded, shuffled, round-robin order so baseline and
    post captures differ (honest variation), never a manufactured "recovery".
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

    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        path = self._pool[self._cursor % len(self._pool)]
        self._cursor += 1
        return path


class MockSpeaker:
    """Logs playback and (optionally) plays locally via sounddevice.

    Does NOT block for ``duration_s`` in simulation — it records the intended
    window on the returned handle. Set ``audible=True`` to actually emit sound
    on the dev machine (requires the optional ``sounddevice`` package).
    """

    def __init__(self, audible: bool = False) -> None:
        self.audible = audible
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
    """Synthetic environmental sensors with mild seeded noise + battery drain."""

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
