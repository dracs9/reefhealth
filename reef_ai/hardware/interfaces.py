"""Device interfaces (structural typing via Protocol).

Any object implementing these methods is a valid driver — mock today, real
Jetson/Pi hardware later. The orchestration layer depends only on these.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol, runtime_checkable


@dataclass
class EnvReading:
    """A single environmental sensor sample."""

    temperature_c: Optional[float] = None
    depth_m: Optional[float] = None
    gps_lat: Optional[float] = None
    gps_lon: Optional[float] = None
    battery_v: Optional[float] = None
    sensor_ts: datetime = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.sensor_ts is None:
            self.sensor_ts = datetime.now(timezone.utc)

    def as_db_kwargs(self) -> dict:
        return {
            "temperature_c": self.temperature_c,
            "depth_m": self.depth_m,
            "gps_lat": self.gps_lat,
            "gps_lon": self.gps_lon,
            "battery_v": self.battery_v,
            "sensor_ts": self.sensor_ts,
        }


@dataclass
class PlaybackHandle:
    """Returned by Speaker.play — describes what was actually emitted."""

    sound_path: Path
    volume: float
    duration_s: float
    started_at: datetime
    ended_at: datetime


@runtime_checkable
class Hydrophone(Protocol):
    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        """Capture ``seconds`` of audio and return a path to the WAV written."""
        ...


@runtime_checkable
class Speaker(Protocol):
    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        """Emit ``sound_path`` at ``volume`` (0..1) for ``duration_s`` seconds."""
        ...

    def stop(self) -> None:
        """Stop any in-progress playback."""
        ...


@runtime_checkable
class SensorArray(Protocol):
    def read(self) -> EnvReading:
        """Read the current environmental sensors."""
        ...
