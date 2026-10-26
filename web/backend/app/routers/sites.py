from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db.models import Analysis, Recording, Site, User
from app.db.session import get_db
from app.schemas import SiteIn, SiteOut

router = APIRouter(prefix="/sites", tags=["sites"])


def _site_out(db: Session, site: Site) -> SiteOut:
    n_recordings = len(db.scalars(select(Recording.id).where(Recording.site_id == site.id)).all())
    scored = db.execute(
        select(Analysis.health_score, Recording.recorded_at, Analysis.created_at)
        .join(Recording, Analysis.recording_id == Recording.id)
        .where(Recording.site_id == site.id, Analysis.status == "done")
    ).all()
    out = SiteOut.model_validate(site)
    out.n_recordings = n_recordings
    if scored:
        out.mean_health_score = sum(r[0] for r in scored) / len(scored)
        latest = max(scored, key=lambda r: (r[1] or r[2]).replace(tzinfo=None))
        out.latest_health_score = latest[0]
    return out


@router.get("", response_model=list[SiteOut])
def list_sites(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[SiteOut]:
    sites = db.scalars(select(Site).where(Site.owner_id == user.id).order_by(Site.name)).all()
    return [_site_out(db, s) for s in sites]


@router.post("", response_model=SiteOut, status_code=201)
def create_site(body: SiteIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> SiteOut:
    site = Site(owner_id=user.id, **body.model_dump())
    db.add(site)
    db.commit()
    return _site_out(db, site)
