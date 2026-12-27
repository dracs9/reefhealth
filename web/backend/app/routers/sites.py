"""Sites and monitoring trends.

Scores from the Fast (heuristic) and Full (pipeline) models are on different
footings, so every aggregate here is computed per model and never mixed: site
stats are keyed by model, and trends take a single ``model``.

Trend time is the recording time when the user gave one, else the analysis
time. Each point says which, because an upload date is not a field date.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import current_user, get_owned
from app.db.models import Analysis, Recording, Site, User
from app.db.session import get_db
from app.schemas import (
    CompareOut,
    CompareSeries,
    ModelName,
    ModelStats,
    MonthlyCounts,
    SiteIn,
    SiteOut,
    SitePatch,
    TrendMetric,
    TrendPoint,
    TrendsOut,
)

router = APIRouter(prefix="/sites", tags=["sites"])

MAX_COMPARE = 4
RECENT = 12


def _aware(dt: datetime) -> datetime:
    # SQLite drops tzinfo; everything stored is UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _done_rows(db: Session, site_id: str, model: Optional[str] = None):
    q = (select(Analysis, Recording)
         .join(Recording, Analysis.recording_id == Recording.id)
         .where(Recording.site_id == site_id, Analysis.status == "done"))
    if model is not None:
        q = q.where(Analysis.model == model)
    return db.execute(q).all()


def _when(a: Analysis, rec: Recording) -> tuple[datetime, str]:
    if rec.recorded_at is not None:
        return _aware(rec.recorded_at), "recorded_at"
    return _aware(a.created_at), "created_at"


def _site_out(db: Session, site: Site) -> SiteOut:
    out = SiteOut.model_validate(site)
    out.n_recordings = len(db.scalars(select(Recording.id).where(Recording.site_id == site.id)).all())
    by_model: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    for a, rec in _done_rows(db, site.id):
        if a.health_score is not None:
            by_model[a.model].append((_when(a, rec)[0], a.health_score))
    for model, rows in by_model.items():
        rows.sort(key=lambda r: r[0])
        scores = [s for _, s in rows]
        out.stats[model] = ModelStats(n=len(scores), mean=sum(scores) / len(scores),
                                      latest=scores[-1], recent=scores[-RECENT:])
    return out


def _value(a: Analysis, metric: str) -> Optional[float]:
    if metric == "health_score":
        return a.health_score
    v = (a.indicators or {}).get(metric)
    return float(v) if isinstance(v, (int, float)) else None


def _points(db: Session, site_id: str, metric: str, model: str,
            start: Optional[datetime], end: Optional[datetime]) -> list[TrendPoint]:
    points = []
    for a, rec in _done_rows(db, site_id, model):
        t, source = _when(a, rec)
        if (start and t < _aware(start)) or (end and t > _aware(end)):
            continue
        v = _value(a, metric)
        if v is None:
            continue
        points.append(TrendPoint(
            analysis_id=a.id, t=t, t_source=source, value=v,     # type: ignore[arg-type]
            predicted_class=a.predicted_class or "", filename=rec.filename,
            in_domain=(a.domain_check or {}).get("in_domain") if a.domain_check else None,
        ))
    return sorted(points, key=lambda p: p.t)


def _monthly(points: list[TrendPoint]) -> list[MonthlyCounts]:
    months: dict[str, MonthlyCounts] = {}
    for p in points:
        key = p.t.strftime("%Y-%m")
        m = months.setdefault(key, MonthlyCounts(month=key))
        if p.predicted_class in ("Healthy", "Restored", "Degraded"):
            setattr(m, p.predicted_class, getattr(m, p.predicted_class) + 1)
    return [months[k] for k in sorted(months)]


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


# Declared before /{site_id} so "compare" isn't taken for an id.
@router.get("/compare", response_model=CompareOut)
def compare_sites(ids: str = Query(..., description="Comma-separated site ids, at most 4"),
                  metric: TrendMetric = "health_score", model: ModelName = "fast",
                  start: Optional[datetime] = Query(None, alias="from"),
                  end: Optional[datetime] = Query(None, alias="to"),
                  user: User = Depends(current_user), db: Session = Depends(get_db)) -> CompareOut:
    site_ids = list(dict.fromkeys(i for i in ids.split(",") if i))
    if not site_ids:
        raise HTTPException(status_code=422, detail="Choose at least one site.")
    if len(site_ids) > MAX_COMPARE:
        raise HTTPException(status_code=422, detail=f"Compare at most {MAX_COMPARE} sites at a time.")
    sites = [get_owned(db, Site, sid, user) for sid in site_ids]
    return CompareOut(metric=metric, model=model, series=[
        CompareSeries(site_id=s.id, name=s.name, points=_points(db, s.id, metric, model, start, end))
        for s in sites
    ])


@router.get("/{site_id}", response_model=SiteOut)
def get_site(site_id: str, user: User = Depends(current_user),
             db: Session = Depends(get_db)) -> SiteOut:
    return _site_out(db, get_owned(db, Site, site_id, user))


@router.patch("/{site_id}", response_model=SiteOut)
def update_site(site_id: str, body: SitePatch, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> SiteOut:
    site = get_owned(db, Site, site_id, user)
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "name" and value is None:
            continue                             # a site always has a name
        setattr(site, field, value)
    db.commit()
    return _site_out(db, site)


@router.delete("/{site_id}", status_code=204)
def delete_site(site_id: str, user: User = Depends(current_user),
                db: Session = Depends(get_db)) -> Response:
    """Delete the site. Its recordings and analyses are kept, unassigned."""
    site = get_owned(db, Site, site_id, user)
    for rec in db.scalars(select(Recording).where(Recording.site_id == site.id)):
        rec.site_id = None                       # explicit: SQLite ignores ON DELETE SET NULL
    db.delete(site)
    db.commit()
    return Response(status_code=204)


@router.get("/{site_id}/trends", response_model=TrendsOut)
def site_trends(site_id: str, metric: TrendMetric = "health_score", model: ModelName = "fast",
                start: Optional[datetime] = Query(None, alias="from"),
                end: Optional[datetime] = Query(None, alias="to"),
                user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrendsOut:
    site = get_owned(db, Site, site_id, user)
    points = _points(db, site.id, metric, model, start, end)
    # Class distribution always describes the health classes, whatever metric is plotted.
    class_points = points if metric == "health_score" else _points(db, site.id, "health_score",
                                                                   model, start, end)
    return TrendsOut(site_id=site.id, metric=metric, model=model, points=points,
                     monthly=_monthly(class_points))
