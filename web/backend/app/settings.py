"""Runtime configuration. Every field is mirrored in ``web/.env.example``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# web/backend/app/settings.py -> repo root is three levels up from web/backend
BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / "web" / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "dev"                                   # dev | test | prod
    database_url: str = "postgresql+psycopg://marine:marine@localhost:5433/marine"
    redis_url: str = "redis://localhost:6379/0"
    frontend_origin: str = "http://localhost:3000"
    public_api_base: str = "http://localhost:8000"     # absolute URL browsers can reach (local-storage uploads)

    # --- auth ---
    jwt_secret: str = "change-me-dev-only-not-a-real-secret-32b"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    unverified_analysis_limit: int = 3
    auth_rate_limit: str = "10/minute"
    cookie_secure: bool = False
    # The browser reaches the API through the Next.js /api rewrite, so the
    # refresh cookie lives under /api/auth. Direct API clients (tests) use /auth.
    refresh_cookie_path: str = "/api/auth"

    # --- email (dev: Mailpit on 1025, or console when smtp_host is empty) ---
    smtp_host: str = ""
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Marine AI <no-reply@marine.local>"

    # --- storage: "s3" (S3-compatible; RustFS in compose) or "local" ---
    storage_backend: str = "s3"
    s3_endpoint_url: str = "http://localhost:9000"     # server-side endpoint
    s3_public_endpoint_url: str = "http://localhost:9000"  # endpoint in presigned URLs given to browsers
    s3_bucket: str = "marine-ai"
    s3_access_key: str = "s3admin"
    s3_secret_key: str = "s3admin-secret"
    s3_region: str = "us-east-1"
    local_storage_dir: Path = REPO_ROOT / "artifacts" / "web_storage"

    max_upload_bytes: int = 500 * 1024 * 1024
    min_duration_s: float = 5.0

    # --- ML (SurfPerch / checkpoint locations come from reefhealth.paths) ---
    health_estimator_name: str = "logistic_regression"
    demo_sample_path: Path = (
        REPO_ROOT / "datasets" / "seed_pool" / "H.BaF1.1055.1678278701.180827.1.1.wav"
    )
    task_always_eager: bool = False                    # tests: run analyses inline


@lru_cache
def get_settings() -> Settings:
    return Settings()
