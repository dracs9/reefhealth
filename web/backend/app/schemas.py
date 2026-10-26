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


class SitePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    description: Optional[str] = Field(default=None, max_length=2000)


class ModelStats(BaseModel):
    """Health-score summary for ONE model. Fast and Full are never averaged together."""

    n: int
    mean: float
    latest: float
    recent: list[float]                       # oldest → newest, at most 12


class SiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    lat: Optional[float]
    lon: Optional[float]
    description: Optional[str]
    created_at: datetime
    n_recordings: int = 0
    stats: dict[str, ModelStats] = {}         # keyed by model: "fast" / "full"


TrendMetric = Literal["health_score", "aci", "hf_energy_ratio", "lf_noise_dbfs",
                      "spectral_entropy", "boat_noise_fraction"]


class TrendPoint(BaseModel):
    analysis_id: str
    t: datetime
    t_source: Literal["recorded_at", "created_at"]
    value: float
    predicted_class: str
    filename: str
    in_domain: Optional[bool] = None          # Full model only


class MonthlyCounts(BaseModel):
    month: str                                # YYYY-MM
    Healthy: int = 0
    Restored: int = 0
    Degraded: int = 0


class TrendsOut(BaseModel):
    site_id: str
    metric: TrendMetric
    model: ModelName
    points: list[TrendPoint]
    monthly: list[MonthlyCounts]


class CompareSeries(BaseModel):
    site_id: str
    name: str
    points: list[TrendPoint]


class CompareOut(BaseModel):
    metric: TrendMetric
    model: ModelName
    series: list[CompareSeries]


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
    share_url: Optional[str] = None           # set while a public link is active


class ShareOut(BaseModel):
    token: str
    url: str


class PublicRecordingOut(BaseModel):
    """What a public link reveals about the recording: no id, notes or object keys."""

    model_config = ConfigDict(from_attributes=True)

    filename: str
    size_bytes: Optional[int]
    duration_s: Optional[float]
    sample_rate: Optional[int]
    recorded_at: Optional[datetime]
    depth_m: Optional[float]
    hydrophone: Optional[str]


class PublicReportOut(BaseModel):
    """A shared report. No owner, coordinates, notes or internal ids."""

    status: str
    model: str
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
    finished_at: Optional[datetime]
    recording: PublicRecordingOut
    site_name: Optional[str] = None
    segments: list[SegmentOut] = []
    reference_ranges: dict[str, Any] = {}


# --- account ----------------------------------------------------------------
class MePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    organization: Optional[str] = Field(default=None, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=256)


class DeleteAccountIn(BaseModel):
    password: str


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
