from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.auth.ratelimit import limiter
from app.auth.router import AUTH_LIMIT, _clear_session, _issue_session
from app.auth.security import hash_password, verify_password
from app.db.models import Analysis, EmailToken, Recording, RefreshToken, Segment, Site, User
from app.db.session import get_db
from app.schemas import DeleteAccountIn, MePatch, PasswordChangeIn, SessionOut, UserOut
from app.storage.base import get_storage

router = APIRouter(tags=["me"])
log = logging.getLogger("marine.account")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: MePatch, user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    data = body.model_dump(exclude_unset=True)
    if data.get("name") is not None:
        user.name = data["name"].strip()
    if "organization" in data:
        user.organization = (data["organization"] or "").strip() or None
    db.commit()
    return user


@router.post("/me/password", response_model=SessionOut)
@limiter.limit(AUTH_LIMIT)
def change_password(request: Request, body: PasswordChangeIn, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> SessionOut:
    """Change the password and sign out every other session; this one gets a fresh token."""
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    now = datetime.now(timezone.utc)
    for rt in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id,
                                                    RefreshToken.revoked_at.is_(None))):
        rt.revoked_at = now
    db.commit()
    return _issue_session(db, user, response)


@router.delete("/me", status_code=204)
@limiter.limit(AUTH_LIMIT)
def delete_account(request: Request, body: DeleteAccountIn, response: Response,
                   user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Delete the account, its stored audio and spectrograms, and all its rows."""
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=400, detail="The password is incorrect.")

    storage = get_storage()
    keys = [k for (k,) in db.execute(select(Recording.object_key).where(Recording.owner_id == user.id))]
    keys += [k for (k,) in db.execute(select(Analysis.spectrogram_key)
                                      .where(Analysis.owner_id == user.id)) if k]
    failed = 0
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            failed += 1
    if failed:
        log.warning("account %s deleted with %d storage objects not removed", user.id, failed)

    # Explicit order: SQLite (tests) doesn't enforce ON DELETE CASCADE.
    analysis_ids = select(Analysis.id).where(Analysis.owner_id == user.id)
    db.execute(delete(Segment).where(Segment.analysis_id.in_(analysis_ids)))
    db.execute(delete(Analysis).where(Analysis.owner_id == user.id))
    db.execute(delete(Recording).where(Recording.owner_id == user.id))
    db.execute(delete(Site).where(Site.owner_id == user.id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.execute(delete(EmailToken).where(EmailToken.user_id == user.id))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()

    out = Response(status_code=204)
    _clear_session(out)
    return out
