"""Pydantic request/response models for the API."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class CaptureRequest(BaseModel):
    seconds: float = 60.0
    mode: str = "scheduled"          # continuous | scheduled | event
    trigger_reason: str = ""


class UploadRequest(BaseModel):
    path: str                         # server-local WAV path (edge device)
    seconds: float = 60.0
    assess: bool = True


class EstimateRequest(BaseModel):
    recording_id: Optional[int] = None
    path: Optional[str] = None


class PlaybackStartRequest(BaseModel):
    sound_id: Optional[int] = None
    category: Optional[str] = None
    volume: Optional[float] = None
    duration_s: Optional[float] = None


class RunCycleRequest(BaseModel):
    now_hour: Optional[int] = None    # override local hour (for testing schedules)


class RecordingResponse(BaseModel):
    recording_id: int
    path: str
    duration_s: float
    sample_rate: int
    env: Optional[dict[str, Any]] = None
