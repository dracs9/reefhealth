"""ORM models for the Marine AI web platform.

Separate from ``reef_ai.db`` (the station's SQLite store): this database holds
multi-user web state. IDs are UUID strings so they are not enumerable.

Health classes are the repo's own Degraded / Restored / Healthy. There is no
"noisy" class — boat noise is an indicator (``soundscape`` / ``indicators``).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, utcnow


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(200))
    organization: Mapped[Optional[str]] = mapped_column(String(200), default=None)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RefreshToken(Base):
    """One row per issued refresh token. Rotated on every use; only hashes stored."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailToken(Base):
    """Single-use email-verification / password-reset token (hash only)."""

    __tablename__ = "email_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))          # verify | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[Optional[float]] = mapped_column(Float, default=None)
    lon: Mapped[Optional[float]] = mapped_column(Float, default=None)
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), index=True, default=None
    )
    object_key: Mapped[str] = mapped_column(String(512))
    filename: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    duration_s: Mapped[Optional[float]] = mapped_column(Float, default=None)
    sample_rate: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    recorded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)
    depth_m: Mapped[Optional[float]] = mapped_column(Float, default=None)
    hydrophone: Mapped[Optional[str]] = mapped_column(String(200), default=None)
    notes: Mapped[Optional[str]] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    site: Mapped[Optional[Site]] = relationship()


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recording_id: Mapped[str] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), index=True
    )
    model: Mapped[str] = mapped_column(String(16))             # fast | full
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|processing|done|failed
    stage: Mapped[str] = mapped_column(String(16), default="uploaded")
    error: Mapped[Optional[str]] = mapped_column(Text, default=None)

    model_version: Mapped[Optional[str]] = mapped_column(String(120), default=None)
    validated: Mapped[Optional[bool]] = mapped_column(Boolean, default=None)
    predicted_class: Mapped[Optional[str]] = mapped_column(String(16), default=None)
    probabilities: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)
    health_score: Mapped[Optional[float]] = mapped_column(Float, default=None)
    indicators: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)
    band_energy: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)
    soundscape: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)
    # Full model: health-model inputs vs its training distribution (see ml.inference).
    domain_check: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)
    spectrogram_key: Mapped[Optional[str]] = mapped_column(String(512), default=None)
    spectrogram_meta: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType, default=None)

    share_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)

    recording: Mapped[Recording] = relationship()
    segments: Mapped[list["Segment"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="Segment.index"
    )


class Segment(Base):
    __tablename__ = "segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    index: Mapped[int] = mapped_column(Integer)
    start_s: Mapped[float] = mapped_column(Float)
    predicted_class: Mapped[str] = mapped_column(String(16))
    probabilities: Mapped[dict[str, Any]] = mapped_column(JSONType)
    health_score: Mapped[float] = mapped_column(Float)
    indicators: Mapped[dict[str, Any]] = mapped_column(JSONType)

    analysis: Mapped[Analysis] = relationship(back_populates="segments")
