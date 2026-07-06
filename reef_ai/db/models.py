"""SQLAlchemy ORM models for the reef_ai platform.

Schema mirrors the deployment/experiment lifecycle. Columns map directly onto
fields already produced by ``reefhealth.inference.pipeline.RecordingResult``,
so persistence is a thin adapter, not a re-computation.

JSON columns store variable-width structures (per-group fish activity, class
probabilities, dominant frequencies) as portable SQLite JSON. Uses SQLAlchemy
2.0 typed ``Mapped`` columns so attribute access returns real Python types.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import ForeignKey, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Deployment(Base):
    __tablename__ = "deployments"

    id: Mapped[int] = mapped_column(primary_key=True)
    deployment_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    site_name: Mapped[Optional[str]] = mapped_column(String, default=None)
    gps_lat: Mapped[Optional[float]] = mapped_column(default=None)
    gps_lon: Mapped[Optional[float]] = mapped_column(default=None)
    hardware_profile: Mapped[Optional[str]] = mapped_column(String, default=None)
    started_at: Mapped[datetime] = mapped_column(default=_utcnow)
    notes: Mapped[Optional[str]] = mapped_column(Text, default=None)

    recordings: Mapped[list["Recording"]] = relationship(back_populates="deployment")
    experiments: Mapped[list["Experiment"]] = relationship(back_populates="deployment")


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    deployment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployments.id"), index=True, default=None
    )
    path: Mapped[str] = mapped_column(String)
    started_at: Mapped[datetime] = mapped_column(default=_utcnow)
    duration_s: Mapped[Optional[float]] = mapped_column(default=None)
    sample_rate: Mapped[Optional[int]] = mapped_column(default=None)
    mode: Mapped[Optional[str]] = mapped_column(String, default=None)   # continuous|scheduled|event
    trigger_reason: Mapped[Optional[str]] = mapped_column(String, default=None)

    deployment: Mapped[Optional["Deployment"]] = relationship(back_populates="recordings")
    health_estimate: Mapped[Optional["HealthEstimate"]] = relationship(
        back_populates="recording", uselist=False
    )
    environment: Mapped[Optional["Environment"]] = relationship(
        back_populates="recording", uselist=False
    )


class HealthEstimate(Base):
    __tablename__ = "health_estimates"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), index=True)
    health_score: Mapped[Optional[float]] = mapped_column(default=None)      # 0..100
    predicted_class: Mapped[Optional[str]] = mapped_column(String, default=None)
    class_probabilities: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=None)
    fish_activity: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, default=None)
    shrimp_activity: Mapped[Optional[float]] = mapped_column(default=None)   # HF-energy PROXY
    boat_noise_fraction: Mapped[Optional[float]] = mapped_column(default=None)
    biophony_fraction: Mapped[Optional[float]] = mapped_column(default=None)
    acoustic_richness: Mapped[Optional[float]] = mapped_column(default=None)
    model_version: Mapped[Optional[str]] = mapped_column(String, default=None)

    recording: Mapped["Recording"] = relationship(back_populates="health_estimate")


class Environment(Base):
    __tablename__ = "environment"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), index=True)
    temperature_c: Mapped[Optional[float]] = mapped_column(default=None)
    depth_m: Mapped[Optional[float]] = mapped_column(default=None)
    gps_lat: Mapped[Optional[float]] = mapped_column(default=None)
    gps_lon: Mapped[Optional[float]] = mapped_column(default=None)
    battery_v: Mapped[Optional[float]] = mapped_column(default=None)
    sensor_ts: Mapped[datetime] = mapped_column(default=_utcnow)

    recording: Mapped["Recording"] = relationship(back_populates="environment")


class Sound(Base):
    __tablename__ = "sound_library"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True, index=True)
    path: Mapped[str] = mapped_column(String)
    category: Mapped[Optional[str]] = mapped_column(String, default=None)
    duration_s: Mapped[Optional[float]] = mapped_column(default=None)
    sample_rate: Mapped[Optional[int]] = mapped_column(default=None)
    dominant_freqs: Mapped[Optional[list[Any]]] = mapped_column(JSON, default=None)
    target_species: Mapped[Optional[str]] = mapped_column(String, default=None)
    location: Mapped[Optional[str]] = mapped_column(String, default=None)
    quality: Mapped[Optional[str]] = mapped_column(String, default=None)

    sessions: Mapped[list["PlaybackSession"]] = relationship(back_populates="sound")


class PlaybackSession(Base):
    __tablename__ = "playback_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    deployment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployments.id"), index=True, default=None
    )
    sound_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("sound_library.id"), default=None
    )
    started_at: Mapped[datetime] = mapped_column(default=_utcnow)
    ended_at: Mapped[Optional[datetime]] = mapped_column(default=None)
    volume: Mapped[Optional[float]] = mapped_column(default=None)
    duration_s: Mapped[Optional[float]] = mapped_column(default=None)
    interval_s: Mapped[Optional[float]] = mapped_column(default=None)
    freq_band: Mapped[Optional[str]] = mapped_column(String, default=None)
    decision_reason: Mapped[Optional[str]] = mapped_column(String, default=None)

    sound: Mapped[Optional["Sound"]] = relationship(back_populates="sessions")


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True)
    deployment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("deployments.id"), index=True, default=None
    )
    # Nullable: control (silent) cycles have NO playback session by design.
    playback_session_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("playback_sessions.id"), nullable=True, default=None
    )
    baseline_recording_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("recordings.id"), default=None
    )
    post_recording_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("recordings.id"), default=None
    )
    is_control: Mapped[int] = mapped_column(default=0)   # 1 = silent control cycle
    hypothesis: Mapped[Optional[str]] = mapped_column(Text, default=None)
    started_at: Mapped[datetime] = mapped_column(default=_utcnow)
    ended_at: Mapped[Optional[datetime]] = mapped_column(default=None)

    deployment: Mapped[Optional["Deployment"]] = relationship(back_populates="experiments")
    responses: Mapped[list["Response"]] = relationship(back_populates="experiment")


class Response(Base):
    __tablename__ = "responses"

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"), index=True)
    metric: Mapped[str] = mapped_column(String)   # fish_activity|shrimp|boat_noise|acoustic_diversity|health_score
    value_before: Mapped[Optional[float]] = mapped_column(default=None)
    value_after: Mapped[Optional[float]] = mapped_column(default=None)
    delta: Mapped[Optional[float]] = mapped_column(default=None)
    pct_change: Mapped[Optional[float]] = mapped_column(default=None)
    effect_direction: Mapped[Optional[str]] = mapped_column(String, default=None)

    experiment: Mapped["Experiment"] = relationship(back_populates="responses")
