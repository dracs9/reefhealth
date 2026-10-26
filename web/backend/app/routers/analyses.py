from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import current_user, get_owned
from app.db.models import Analysis, Recording, Site, User
from app.db.session import get_db
from app.ml.validation import UploadRejected, check_extension
from app.routers.models import available_models
from app.routers.uploads import new_object_key
from app.schemas import (
    AnalysisIn,
    AnalysisOut,
    AnalysisPage,
    AnalysisSummary,
    RecordingMeta,
    RecordingOut,
    SampleAnalysisIn,
    SegmentOut,
)
from app.settings import get_settings
from app.storage.base import get_storage
from app.worker.tasks import enqueue

router = APIRouter(prefix="/analyses", tags=["analyses"])

REFERENCE_RANGES = Path(__file__).resolve().parents[1] / "ml" / "reference_ranges.json"


@lru_cache
def reference_ranges() -> dict[str, Any]:
    if not REFERENCE_RANGES.exists():
        return {}
    return json.loads(REFERENCE_RANGES.read_text(encoding="utf-8"))


def _check_model(model: str) -> None:
    info = next(m for m in available_models() if m.id == model)
    if not info.available:
        raise HTTPException(status_code=422, detail=f"The {info.label} model is unavailable: "
                                                    f"{info.unavailable_reason}")


def _check_quota(db: Session, user: User) -> None:
    if user.email_verified:
        return
    limit = get_settings().unverified_analysis_limit
    used = db.scalar(select(func.count()).select_from(Analysis)
                     .where(Analysis.owner_id == user.id)) or 0
    if used >= limit:
        raise HTTPException(status_code=403,
                            detail=f"Confirm your email address to run more than {limit} analyses.")


def _create(db: Session, user: User, object_key: str, filename: str,
            site_id: Optional[str], model: str, meta: RecordingMeta) -> Analysis:
    if site_id is not None:
        get_owned(db, Site, site_id, user)
    rec = Recording(owner_id=user.id, site_id=site_id, object_key=object_key,
                    filename=filename, **meta.model_dump())
    db.add(rec)
    db.flush()
    a = Analysis(owner_id=user.id, recording_id=rec.id, model=model)
    db.add(a)
    db.commit()
    enqueue(a.id)
    db.refresh(a)
    return a


def _summary(a: Analysis) -> AnalysisSummary:
    rec = a.recording
    return AnalysisSummary(
        id=a.id, status=a.status, stage=a.stage, model=a.model,
        predicted_class=a.predicted_class, health_score=a.health_score,
        validated=a.validated, created_at=a.created_at, finished_at=a.finished_at,
        filename=rec.filename, site_id=rec.site_id,
        site_name=rec.site.name if rec.site else None, recorded_at=rec.recorded_at,
    )


def _out(a: Analysis) -> AnalysisOut:
    rec = a.recording
    return AnalysisOut(
        id=a.id, status=a.status, stage=a.stage, model=a.model, error=a.error,
        model_version=a.model_version, validated=a.validated,
        predicted_class=a.predicted_class, probabilities=a.probabilities,
        health_score=a.health_score, indicators=a.indicators, band_energy=a.band_energy,
        soundscape=a.soundscape, domain_check=a.domain_check,
        spectrogram_meta=a.spectrogram_meta,
        created_at=a.created_at, finished_at=a.finished_at,
        recording=RecordingOut.model_validate(rec),
        site_name=rec.site.name if rec.site else None,
        segments=[SegmentOut.model_validate(s) for s in a.segments],
        reference_ranges=reference_ranges() if a.status == "done" else {},
    )


@router.post("", status_code=201)
def create_analysis(body: AnalysisIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict[str, str]:
    # Only objects under the caller's own upload prefix may be analysed.
    if not body.object_key.startswith(f"uploads/{user.id}/"):
        raise HTTPException(status_code=404, detail="Upload not found.")
    try:
        check_extension(body.filename)
    except UploadRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if get_storage().size(body.object_key) is None:
        raise HTTPException(status_code=404, detail="Upload not found. Please upload the file again.")
    _check_model(body.model)
    _check_quota(db, user)
    a = _create(db, user, body.object_key, body.filename, body.site_id, body.model, body.metadata)
    return {"id": a.id, "status": a.status}


@router.get("/sample")
def sample_available(user: User = Depends(current_user)) -> dict[str, bool]:
    return {"available": get_settings().demo_sample_path.exists()}


@router.post("/sample", status_code=201)
def create_sample_analysis(body: SampleAnalysisIn, user: User = Depends(current_user),
                           db: Session = Depends(get_db)) -> dict[str, str]:
    sample = get_settings().demo_sample_path
    if not sample.exists():
        raise HTTPException(status_code=404, detail="No sample recording is installed on this server.")
    _check_model(body.model)
    _check_quota(db, user)
    key = new_object_key(user.id, sample.name)
    get_storage().put_file(key, sample, "audio/wav")
    meta = RecordingMeta(hydrophone="Sample recording (Williams et al. 2025, Sulawesi)",
                         notes="Built-in sample from a healthy-reef plot in Indonesia.")
    a = _create(db, user, key, sample.name, body.site_id, body.model, meta)
    return {"id": a.id, "status": a.status}


@router.get("", response_model=AnalysisPage)
def list_analyses(site_id: Optional[str] = None, page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=100),
                  user: User = Depends(current_user), db: Session = Depends(get_db)) -> AnalysisPage:
    q = select(Analysis).where(Analysis.owner_id == user.id)
    if site_id:
        q = q.join(Recording, Analysis.recording_id == Recording.id).where(Recording.site_id == site_id)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Analysis.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return AnalysisPage(items=[_summary(a) for a in rows], page=page, page_size=page_size,
                        total=total)


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, user: User = Depends(current_user),
                 db: Session = Depends(get_db)) -> AnalysisOut:
    return _out(get_owned(db, Analysis, analysis_id, user))


@router.get("/{analysis_id}/spectrogram.png")
def get_spectrogram(analysis_id: str, user: User = Depends(current_user),
                    db: Session = Depends(get_db)) -> Response:
    a = get_owned(db, Analysis, analysis_id, user)
    if not a.spectrogram_key:
        raise HTTPException(status_code=404, detail="Spectrogram not ready.")
    return Response(get_storage().get_bytes(a.spectrogram_key), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{analysis_id}/audio")
def get_audio_url(analysis_id: str, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """A short-lived signed URL for the audio player (``<audio>`` can't send a bearer token)."""
    a = get_owned(db, Analysis, analysis_id, user)
    return {"url": get_storage().presigned_get(a.recording.object_key, 3600), "expires_in": 3600}


@router.delete("/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: str, user: User = Depends(current_user),
                    db: Session = Depends(get_db)) -> Response:
    a = get_owned(db, Analysis, analysis_id, user)
    rec = a.recording
    storage = get_storage()
    for key in (a.spectrogram_key, rec.object_key):
        if key:
            try:
                storage.delete(key)
            except Exception:  # an orphaned object is better than a stuck delete
                pass
    db.delete(a)
    others = db.scalar(select(func.count()).select_from(Analysis)
                       .where(Analysis.recording_id == rec.id, Analysis.id != a.id))
    if not others:
        db.delete(rec)
    db.commit()
    return Response(status_code=204)
