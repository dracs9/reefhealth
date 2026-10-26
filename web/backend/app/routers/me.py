from __future__ import annotations

from fastapi import APIRouter, Depends

from app.auth.deps import current_user
from app.db.models import User
from app.schemas import UserOut

router = APIRouter(tags=["me"])


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
