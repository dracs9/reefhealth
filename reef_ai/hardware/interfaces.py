"""Device interfaces (structural typing via Protocol).

Any object implementing these methods is a valid driver — mock in simulation,
real Pi hardware in the field. The orchestration layer depends only on these.

Two protocol members exist specifically so real hardware cannot lie about what
happened:

* ``Hydrophone.last_capture`` returns a :class:`CaptureMeta` describing the
  capture that just completed — gain, clipping, dropped frames, and whether the
  level can be expressed in dB re 1 uPa at all. An over-driven or gap-ridden
  capture silently corrupts every downstream acoustic index, so it must be
  recorded alongside the audio, not inferred later.
* ``Speaker.wait`` / ``Speaker.is_playing`` let the experiment loop wait for a
  projector to actually stop before recording the reef's response. Without them
  the station records its own stimulus (see docs/HARDWARE_READINESS.md §2).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol, runtime_checkable


@dataclass
class EnvReading:
    """A single environmental sensor sample.

    Every field is Optional: a partial sensor set is representable, and a driver
    must return ``None`` for a sensor it does not have rather than a synthetic
    stand-in value.
    """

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
class CaptureMeta:
    """What actually happened during a capture — persisted on the recording row.

    ``calibrated`` is the honest flag: False means levels are device-relative
    dBFS and ``spl_db_re_1upa`` is ``None``. The calibration constants travel
    with the recording so old data stays interpretable after a hardware change.
    """

    device: str = ""
    requested_seconds: float = 0.0
    gain_db: float = 0.0               # digital trim applied by the driver
    peak_dbfs: float = 0.0
    rms_dbfs: float = 0.0
    clipped_fraction: float = 0.0      # share of samples at/above the clip threshold
    dropped_frames: int = 0            # frames lost to input overflow
    silent: bool = False               # peak below the configured silence floor
    calibrated: bool = False
    spl_db_re_1upa: Optional[float] = None
    sensitivity_db_re_1v_per_upa: Optional[float] = None
    system_gain_db: float = 0.0
    full_scale_v: Optional[float] = None

    def as_db_kwargs(self) -> dict:
        return {
            "device": self.device,
            "gain_db": self.gain_db,
            "peak_dbfs": self.peak_dbfs,
            "rms_dbfs": self.rms_dbfs,
            "clipped_fraction": self.clipped_fraction,
            "dropped_frames": self.dropped_frames,
            "calibrated": 1 if self.calibrated else 0,
            "spl_db_re_1upa": self.spl_db_re_1upa,
            "sensitivity_db_re_1v_per_upa": self.sensitivity_db_re_1v_per_upa,
            "system_gain_db": self.system_gain_db,
            "full_scale_v": self.full_scale_v,
        }


@dataclass
class PlaybackHandle:
    """Returned by Speaker.play — describes what was actually emitted.

    ``measured`` distinguishes an observed ``ended_at`` (the driver waited for
    the stream to drain and read the clock) from a predicted one (non-blocking
    driver, ``started_at + duration_s``). Only a measured end time can justify
    treating the post-playback capture as a reef response.
    """

    sound_path: Path
    volume: float
    duration_s: float
    started_at: datetime
    ended_at: datetime
    requested_duration_s: float = 0.0
    measured: bool = False

    def __post_init__(self) -> None:
        if not self.requested_duration_s:
            self.requested_duration_s = self.duration_s


@runtime_checkable
class Hydrophone(Protocol):
    def capture(self, seconds: float, sample_rate: int = 32000) -> Path:
        """Capture ``seconds`` of audio and return a path to the WAV written."""
        ...

    def last_capture(self) -> Optional[CaptureMeta]:
        """Metadata for the most recent capture, or None if nothing captured yet."""
        ...


@runtime_checkable
class Speaker(Protocol):
    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        """Emit ``sound_path`` at ``volume`` (0..1) for ``duration_s`` seconds."""
        ...

    def stop(self) -> None:
        """Stop any in-progress playback and mute the amplifier."""
        ...

    def is_playing(self) -> bool:
        """True while audio is still being emitted."""
        ...

    def wait(self, timeout: Optional[float] = None) -> None:
        """Block until playback finishes (or ``timeout`` seconds elapse)."""
        ...


@runtime_checkable
class SensorArray(Protocol):
    def read(self) -> EnvReading:
        """Read the current environmental sensors."""
        ...
