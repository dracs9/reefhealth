"""Passive monitoring — captures audio + environment and persists a recording.

Supports three capture modes (Module 1 spec):
  * continuous       — long/rolling capture (driver-dependent)
  * scheduled        — fixed-interval captures (driven by the scheduler)
  * event_triggered  — captured because a trigger fired (e.g. loud transient)

In simulation the ``MockHydrophone`` serves real WAVs; the recorder reads the
actual file duration/sample-rate rather than trusting the requested length.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import soundfile as sf

from reef_ai.db.repository import Repository
from reef_ai.hardware.interfaces import Hydrophone, SensorArray


@dataclass
class RecordingRef:
    recording_id: int
    path: str
    duration_s: float
    sample_rate: int
    env: Optional[dict[str, Any]] = None


class Recorder:
    def __init__(
        self,
        hydrophone: Hydrophone,
        repo: Repository,
        deployment_id: int,
        sensors: Optional[SensorArray] = None,
        sample_rate: int = 32000,
    ) -> None:
        self.hydrophone = hydrophone
        self.repo = repo
        self.deployment_id = deployment_id
        self.sensors = sensors
        self.sample_rate = sample_rate

    def record(
        self,
        seconds: float,
        mode: str = "scheduled",
        trigger_reason: str = "",
    ) -> RecordingRef:
        path = self.hydrophone.capture(seconds, self.sample_rate)
        duration, sr = self._probe(path, seconds)

        env_reading = self.sensors.read() if self.sensors is not None else None
        env_kwargs = env_reading.as_db_kwargs() if env_reading is not None else None

        rec_id = self.repo.add_recording(
            deployment_id=self.deployment_id,
            path=str(path),
            duration_s=duration,
            sample_rate=sr,
            mode=mode,
            trigger_reason=trigger_reason,
            env=env_kwargs,
        )
        return RecordingRef(
            recording_id=rec_id,
            path=str(path),
            duration_s=duration,
            sample_rate=sr,
            env=env_kwargs,
        )

    @staticmethod
    def _probe(path: Path, requested_seconds: float) -> tuple[float, int]:
        try:
            info = sf.info(str(path))
            return float(info.frames) / float(info.samplerate), int(info.samplerate)
        except Exception:
            return float(requested_seconds), 0
