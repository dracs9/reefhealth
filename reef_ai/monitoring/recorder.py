"""Passive monitoring — captures audio + environment and persists a recording.

Supported capture modes:
  * scheduled        — fixed-interval captures (driven by the scheduler)
  * event_triggered  — captured because a trigger fired (e.g. loud transient)

There is deliberately no ``continuous`` mode: no driver implements a rolling
buffer, and advertising one to a field operator who is deciding how to deploy
the unit would be misleading (docs/HARDWARE_READINESS.md section 2).

The recorder reads the *actual* file duration/sample-rate rather than trusting
the requested length, and stores the driver's :class:`CaptureMeta` — gain,
clipping, dropped frames, calibration constants — on the recording row, so a
corrupt or over-driven capture is visible in the database instead of being
inferred later from indices that it has already skewed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import soundfile as sf

from reef_ai.db.repository import Repository
from reef_ai.hardware.interfaces import CaptureMeta, Hydrophone, SensorArray

CAPTURE_MODES = ("scheduled", "event_triggered")


@dataclass
class RecordingRef:
    recording_id: int
    path: str
    duration_s: float
    sample_rate: int
    env: Optional[dict[str, Any]] = None
    capture: Optional[CaptureMeta] = None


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
        meta = self._capture_meta()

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
            capture=meta.as_db_kwargs() if meta is not None else None,
        )
        return RecordingRef(
            recording_id=rec_id,
            path=str(path),
            duration_s=duration,
            sample_rate=sr,
            env=env_kwargs,
            capture=meta,
        )

    def _capture_meta(self) -> Optional[CaptureMeta]:
        """Driver capture metadata, if the driver reports any."""
        getter = getattr(self.hydrophone, "last_capture", None)
        if getter is None:
            return None
        try:
            return getter()
        except Exception:
            return None

    @staticmethod
    def _probe(path: Path, requested_seconds: float) -> tuple[float, int]:
        try:
            info = sf.info(str(path))
            return float(info.frames) / float(info.samplerate), int(info.samplerate)
        except Exception:
            return float(requested_seconds), 0
