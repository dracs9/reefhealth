"""Typed data-access helpers over the ORM.

Methods return plain ids / dicts rather than live ORM instances so callers
(FastAPI handlers, the experiment runner) never touch detached objects.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select

from reef_ai.db import models
from reef_ai.db.session import make_engine, make_session_factory, session_scope


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _row_to_dict(obj) -> dict[str, Any]:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


class Repository:
    def __init__(self, db_url: str, echo: bool = False) -> None:
        self.engine = make_engine(db_url, echo=echo)
        self.factory = make_session_factory(self.engine)

    # -- deployments -------------------------------------------------------
    def get_or_create_deployment(
        self,
        deployment_id: str,
        site_name: str = "",
        hardware_profile: str = "mock",
        gps_lat: Optional[float] = None,
        gps_lon: Optional[float] = None,
    ) -> int:
        with session_scope(self.factory) as s:
            row = s.scalar(
                select(models.Deployment).where(
                    models.Deployment.deployment_id == deployment_id
                )
            )
            if row is None:
                row = models.Deployment(
                    deployment_id=deployment_id,
                    site_name=site_name,
                    hardware_profile=hardware_profile,
                    gps_lat=gps_lat,
                    gps_lon=gps_lon,
                )
                s.add(row)
                s.flush()
            return row.id

    # -- recordings + environment -----------------------------------------
    def add_recording(
        self,
        deployment_id: int,
        path: str,
        duration_s: float,
        sample_rate: int,
        mode: str = "scheduled",
        trigger_reason: str = "",
        env: Optional[dict[str, Any]] = None,
        capture: Optional[dict[str, Any]] = None,
    ) -> int:
        """Persist a recording.

        ``capture`` carries the driver's :class:`~reef_ai.hardware.interfaces.CaptureMeta`
        as db kwargs (gain, clipping, dropped frames, calibration constants).
        Absent for drivers that cannot report it, leaving those columns NULL —
        which reads as "unknown", not as "clean".
        """
        with session_scope(self.factory) as s:
            rec = models.Recording(
                deployment_id=deployment_id,
                path=path,
                duration_s=duration_s,
                sample_rate=sample_rate,
                mode=mode,
                trigger_reason=trigger_reason,
                started_at=_utcnow(),
                **(capture or {}),
            )
            s.add(rec)
            s.flush()
            if env:
                s.add(models.Environment(recording_id=rec.id, **env))
            return rec.id

    def add_health_estimate(self, recording_id: int, est: dict[str, Any]) -> int:
        with session_scope(self.factory) as s:
            row = models.HealthEstimate(recording_id=recording_id, **est)
            s.add(row)
            s.flush()
            return row.id

    def get_recording(self, recording_id: int) -> Optional[dict[str, Any]]:
        with session_scope(self.factory) as s:
            row = s.get(models.Recording, recording_id)
            return _row_to_dict(row) if row else None

    # -- sound library -----------------------------------------------------
    def add_sound(self, **fields: Any) -> int:
        with session_scope(self.factory) as s:
            existing = s.scalar(
                select(models.Sound).where(models.Sound.name == fields["name"])
            )
            if existing is not None:
                return existing.id
            row = models.Sound(**fields)
            s.add(row)
            s.flush()
            return row.id

    def list_sounds(self, category: Optional[str] = None) -> list[dict[str, Any]]:
        with session_scope(self.factory) as s:
            stmt = select(models.Sound)
            if category:
                stmt = stmt.where(models.Sound.category == category)
            return [_row_to_dict(r) for r in s.scalars(stmt).all()]

    def get_sound(self, sound_id: int) -> Optional[dict[str, Any]]:
        with session_scope(self.factory) as s:
            row = s.get(models.Sound, sound_id)
            return _row_to_dict(row) if row else None

    def count_sounds(self) -> int:
        with session_scope(self.factory) as s:
            return len(s.scalars(select(models.Sound.id)).all())

    # -- playback ----------------------------------------------------------
    def add_playback_session(self, **fields: Any) -> int:
        with session_scope(self.factory) as s:
            row = models.PlaybackSession(**fields)
            s.add(row)
            s.flush()
            return row.id

    def list_playback_sessions(self, limit: int = 100) -> list[dict[str, Any]]:
        with session_scope(self.factory) as s:
            stmt = (
                select(models.PlaybackSession)
                .order_by(models.PlaybackSession.started_at.desc())
                .limit(limit)
            )
            return [_row_to_dict(r) for r in s.scalars(stmt).all()]

    def last_playback_at(self, deployment_id: int) -> Optional[datetime]:
        with session_scope(self.factory) as s:
            return s.scalar(
                select(models.PlaybackSession.started_at)
                .where(models.PlaybackSession.deployment_id == deployment_id)
                .order_by(models.PlaybackSession.started_at.desc())
                .limit(1)
            )

    # -- experiments + responses ------------------------------------------
    def add_experiment(self, **fields: Any) -> int:
        with session_scope(self.factory) as s:
            row = models.Experiment(**fields)
            s.add(row)
            s.flush()
            return row.id

    def add_responses(self, experiment_id: int, rows: list[dict[str, Any]]) -> None:
        with session_scope(self.factory) as s:
            for r in rows:
                s.add(models.Response(experiment_id=experiment_id, **r))

    def get_experiment(self, experiment_id: int) -> Optional[dict[str, Any]]:
        with session_scope(self.factory) as s:
            exp = s.get(models.Experiment, experiment_id)
            if exp is None:
                return None
            d = _row_to_dict(exp)
            d["responses"] = [_row_to_dict(r) for r in exp.responses]
            return d

    def list_experiments(self, limit: int = 100) -> list[dict[str, Any]]:
        with session_scope(self.factory) as s:
            stmt = (
                select(models.Experiment)
                .order_by(models.Experiment.started_at.desc())
                .limit(limit)
            )
            return [_row_to_dict(r) for r in s.scalars(stmt).all()]

    def latest_health(self, deployment_id: int) -> Optional[dict[str, Any]]:
        with session_scope(self.factory) as s:
            stmt = (
                select(models.HealthEstimate)
                .join(models.Recording)
                .where(models.Recording.deployment_id == deployment_id)
                .order_by(models.HealthEstimate.id.desc())
                .limit(1)
            )
            row = s.scalar(stmt)
            return _row_to_dict(row) if row else None
