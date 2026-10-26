"""Pydantic v2 request/response models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

ModelName = Literal["fast", "full"]


# --- auth -----------------------------------------------------------------
class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    organization: Optional[str] = Field(default=None, max_length=200)
    consent: bool

    @field_validator("consent")
    @classmethod
    def _must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You need to accept the terms to create an account.")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str
    organization: Optional[str]
    email_verified: bool
    created_at: datetime


class SessionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- sites ----------------------------------------------------------------
class SiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    description: Optional[str] = Field(default=None, max_length=2000)


class SiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    lat: Optional[float]
    lon: Optional[float]
    description: Optional[str]
    created_at: datetime
    n_recordings: int = 0
    mean_health_score: Optional[float] = None
    latest_health_score: Optional[float] = None


# --- uploads / analyses ---------------------------------------------------
class PresignIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = ""
    size_bytes: int = Field(gt=0)


class PresignOut(BaseModel):
    upload_url: str
    fields: dict[str, str]
    object_key: str
    max_bytes: int


class RecordingMeta(BaseModel):
    recorded_at: Optional[datetime] = None
    depth_m: Optional[float] = Field(default=None, ge=0, le=11000)
    hydrophone: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=5000)


class AnalysisIn(BaseModel):
    object_key: str
    filename: str = Field(min_length=1, max_length=255)
    site_id: Optional[str] = None
    model: ModelName = "fast"
    metadata: RecordingMeta = RecordingMeta()


class SampleAnalysisIn(BaseModel):
    model: ModelName = "fast"
    site_id: Optional[str] = None


class SegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    index: int
    start_s: float
    predicted_class: str
    probabilities: dict[str, float]
    health_score: float
    indicators: dict[str, Any]


class RecordingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    site_id: Optional[str]
    size_bytes: Optional[int]
    duration_s: Optional[float]
    sample_rate: Optional[int]
    recorded_at: Optional[datetime]
    depth_m: Optional[float]
    hydrophone: Optional[str]
    notes: Optional[str]


class AnalysisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    stage: str
    model: str
    predicted_class: Optional[str]
    health_score: Optional[float]
    validated: Optional[bool]
    created_at: datetime
    finished_at: Optional[datetime]
    filename: str
    site_id: Optional[str]
    site_name: Optional[str]
    recorded_at: Optional[datetime]


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    stage: str
    model: str
    error: Optional[str]
    model_version: Optional[str]
    validated: Optional[bool]
    predicted_class: Optional[str]
    probabilities: Optional[dict[str, float]]
    health_score: Optional[float]
    indicators: Optional[dict[str, Any]]
    band_energy: Optional[dict[str, Any]]
    soundscape: Optional[dict[str, Any]]
    domain_check: Optional[dict[str, Any]]
    spectrogram_meta: Optional[dict[str, Any]]
    created_at: datetime
    finished_at: Optional[datetime]
    recording: RecordingOut
    site_name: Optional[str] = None
    segments: list[SegmentOut] = []
    reference_ranges: dict[str, Any] = {}


class AnalysisPage(BaseModel):
    items: list[AnalysisSummary]
    page: int
    page_size: int
    total: int


class ModelInfo(BaseModel):
    id: ModelName
    label: str
    description: str
    validated: bool
    available: bool
    unavailable_reason: Optional[str] = None
