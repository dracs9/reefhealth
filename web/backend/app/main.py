"""Marine AI web API.

Run (dev):  uvicorn app.main:app --reload --port 8000   (from web/backend)
Docs at /docs.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.auth.ratelimit import limiter
from app.auth.router import router as auth_router
from app.db.session import get_engine
from app.routers import analyses, me, models, public, sites, uploads
from app.settings import get_settings

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("marine.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if get_settings().storage_backend == "s3":
        from app.storage.base import get_storage
        from app.storage.s3 import S3Storage

        storage = get_storage()
        assert isinstance(storage, S3Storage)
        try:
            storage.ensure_bucket()
        except Exception:
            log.exception("could not prepare the S3 bucket; uploads will fail until it exists")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Marine AI",
    version="0.1.0",
    description=(
        "Passive acoustic monitoring of coral reefs. Health scores are experimental "
        "estimates; sound-event detections are the validated output."
    ),
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth_router, me.router, sites.router, uploads.router, analyses.router, models.router,
          public.router):
    app.include_router(r)


@app.get("/healthz", tags=["ops"])
def healthz() -> dict[str, str]:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
