"""Request dependencies: the current user and owner-scoped lookups.

Owner checks return 404 (not 403) so a user cannot probe for other users' IDs.
"""

from __future__ import annotations

from typing import TypeVar

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.db.models import Analysis, Site, User
from app.db.session import get_db

_bearer = HTTPBearer(auto_error=False)

T = TypeVar("T", Site, Analysis)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    user_id = decode_access_token(creds.credentials) if creds else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not signed in or session expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_owned(db: Session, model: type[T], obj_id: str, user: User) -> T:
    obj = db.get(model, obj_id)
    if obj is None or obj.owner_id != user.id:
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found.")
    return obj
