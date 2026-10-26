"""Email + password auth: argon2 hashes, 15-min JWT access tokens, and a
rotating opaque refresh token in an httpOnly cookie.

A second, non-sensitive cookie (``ma_session=1``) lets the Next.js middleware
gate ``/app/*`` without ever seeing a credential.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import email as mail
from app.auth.deps import current_user
from app.auth.ratelimit import limiter
from app.auth.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)
from app.db.models import EmailToken, RefreshToken, User
from app.db.session import get_db
from app.schemas import (
    EmailIn,
    LoginIn,
    ResetPasswordIn,
    SessionOut,
    SignupIn,
    TokenIn,
    UserOut,
)
from app.settings import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "ma_refresh"
SESSION_COOKIE = "ma_session"
AUTH_LIMIT = get_settings().auth_rate_limit
VERIFY_TTL = timedelta(hours=48)
RESET_TTL = timedelta(hours=1)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    # SQLite drops tzinfo; everything we store is UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _issue_session(db: Session, user: User, response: Response) -> SessionOut:
    s = get_settings()
    token, token_hash = new_opaque_token()
    max_age = s.refresh_token_days * 86400
    db.add(RefreshToken(user_id=user.id, token_hash=token_hash,
                        expires_at=_now() + timedelta(days=s.refresh_token_days)))
    db.commit()
    response.set_cookie(REFRESH_COOKIE, token, max_age=max_age, httponly=True,
                        secure=s.cookie_secure, samesite="lax", path=s.refresh_cookie_path)
    response.set_cookie(SESSION_COOKIE, "1", max_age=max_age, httponly=False,
                        secure=s.cookie_secure, samesite="lax", path="/")
    return SessionOut(access_token=create_access_token(user.id),
                      user=UserOut.model_validate(user))


def _clear_session(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(REFRESH_COOKIE, path=s.refresh_cookie_path)
    response.delete_cookie(SESSION_COOKIE, path="/")


def _new_email_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    token, token_hash = new_opaque_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=token_hash,
                      expires_at=_now() + ttl))
    db.commit()
    return token


def _consume_email_token(db: Session, token: str, purpose: str) -> User:
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(token),
                                             EmailToken.purpose == purpose))
    if row is None or row.used_at is not None or _aware(row.expires_at) < _now():
        raise HTTPException(status_code=400, detail="This link is invalid or has expired.")
    row.used_at = _now()
    user = db.get(User, row.user_id)
    assert user is not None
    return user


@router.post("/signup", response_model=SessionOut, status_code=201)
@limiter.limit(AUTH_LIMIT)
def signup(request: Request, body: SignupIn, response: Response,
           db: Session = Depends(get_db)) -> SessionOut:
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(body.password),
                name=body.name.strip(), organization=(body.organization or None))
    db.add(user)
    db.commit()
    mail.send_verification(user.email, _new_email_token(db, user, "verify", VERIFY_TTL))
    return _issue_session(db, user, response)


@router.post("/login", response_model=SessionOut)
@limiter.limit(AUTH_LIMIT)
def login(request: Request, body: LoginIn, response: Response,
          db: Session = Depends(get_db)) -> SessionOut:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return _issue_session(db, user, response)


@router.post("/refresh", response_model=SessionOut)
@limiter.limit("60/minute")
def refresh(request: Request, response: Response,
            db: Session = Depends(get_db)) -> SessionOut | JSONResponse:
    token = request.cookies.get(REFRESH_COOKIE)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token))) \
        if token else None
    if row is None or row.revoked_at is not None or _aware(row.expires_at) < _now():
        # Return (not raise) so the cookie deletions reach the browser; otherwise
        # a stale ma_session marker would keep bouncing /login <-> /app.
        expired = JSONResponse({"detail": "Session expired. Please sign in again."},
                               status_code=status.HTTP_401_UNAUTHORIZED)
        _clear_session(expired)
        return expired
    row.revoked_at = _now()                  # rotate: each refresh token works once
    user = db.get(User, row.user_id)
    assert user is not None
    return _issue_session(db, user, response)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)))
        if row is not None and row.revoked_at is None:
            row.revoked_at = _now()
            db.commit()
    response.status_code = 204
    _clear_session(response)
    return response


@router.post("/forgot-password", status_code=202)
@limiter.limit(AUTH_LIMIT)
def forgot_password(request: Request, body: EmailIn, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is not None:
        mail.send_password_reset(user.email, _new_email_token(db, user, "reset", RESET_TTL))
    # Same answer either way, so the endpoint can't be used to enumerate accounts.
    return {"detail": "If an account exists for this email, a reset link is on its way."}


@router.post("/reset-password", status_code=200)
@limiter.limit(AUTH_LIMIT)
def reset_password(request: Request, body: ResetPasswordIn,
                   db: Session = Depends(get_db)) -> dict:
    user = _consume_email_token(db, body.token, "reset")
    user.password_hash = hash_password(body.password)
    # Sign out every existing session.
    for rt in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id,
                                                    RefreshToken.revoked_at.is_(None))):
        rt.revoked_at = _now()
    db.commit()
    return {"detail": "Password updated. You can sign in now."}


@router.post("/verify-email", response_model=UserOut)
@limiter.limit(AUTH_LIMIT)
def verify_email(request: Request, body: TokenIn, db: Session = Depends(get_db)) -> User:
    user = _consume_email_token(db, body.token, "verify")
    user.email_verified = True
    db.commit()
    return user


@router.post("/resend-verification", status_code=202)
@limiter.limit("3/minute")
def resend_verification(request: Request, user: User = Depends(current_user),
                        db: Session = Depends(get_db)) -> dict:
    if not user.email_verified:
        mail.send_verification(user.email, _new_email_token(db, user, "verify", VERIFY_TTL))
    return {"detail": "Verification email sent."}
