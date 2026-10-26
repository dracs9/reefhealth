"""Public, read-only shared reports.

A link exposes the report, spectrogram and audio of one analysis. It never
exposes the owner, the site's coordinates, recording notes or internal ids.
Revoking the link (or deleting the analysis) makes every URL here 404.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.ratelimit import limiter
from app.db.models import Analysis
from app.db.session import get_db
from app.routers.analyses import reference_ranges
from app.schemas import PublicRecordingOut, PublicReportOut, SegmentOut
from app.storage.base import get_storage

router = APIRouter(prefix="/public/reports", tags=["public"])
PUBLIC_LIMIT = "120/minute"


def _shared(db: Session, token: str) -> Analysis:
    a = db.scalar(select(Analysis).where(Analysis.share_token == token)) if len(token) >= 16 else None
    if a is None or a.status != "done":
        raise HTTPException(status_code=404, detail="This shared report doesn't exist or was revoked.")
    return a


@router.get("/{token}", response_model=PublicReportOut)
@limiter.limit(PUBLIC_LIMIT)
def public_report(request: Request, token: str, db: Session = Depends(get_db)) -> PublicReportOut:
    a = _shared(db, token)
    rec = a.recording
    return PublicReportOut(
        status=a.status, model=a.model, model_version=a.model_version, validated=a.validated,
        predicted_class=a.predicted_class, probabilities=a.probabilities,
        health_score=a.health_score, indicators=a.indicators, band_energy=a.band_energy,
        soundscape=a.soundscape, domain_check=a.domain_check,
        spectrogram_meta=a.spectrogram_meta, finished_at=a.finished_at,
        recording=PublicRecordingOut.model_validate(rec),
        site_name=rec.site.name if rec.site else None,
        segments=[SegmentOut.model_validate(s) for s in a.segments],
        reference_ranges=reference_ranges(),
    )


@router.get("/{token}/spectrogram.png")
@limiter.limit(PUBLIC_LIMIT)
def public_spectrogram(request: Request, token: str, db: Session = Depends(get_db)) -> Response:
    a = _shared(db, token)
    if not a.spectrogram_key:
        raise HTTPException(status_code=404, detail="Spectrogram not available.")
    return Response(get_storage().get_bytes(a.spectrogram_key), media_type="image/png",
                    headers={"Cache-Control": "public, max-age=300"})


@router.get("/{token}/audio")
@limiter.limit(PUBLIC_LIMIT)
def public_audio(request: Request, token: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    a = _shared(db, token)
    # Short-lived: a revoked link stops issuing URLs, and old ones expire soon after.
    return {"url": get_storage().presigned_get(a.recording.object_key, 900), "expires_in": 900}
