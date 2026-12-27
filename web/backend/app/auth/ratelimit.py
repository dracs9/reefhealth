from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.settings import get_settings


def _storage_uri() -> str:
    s = get_settings()
    # In-memory under test so the suite needs no Redis.
    return "memory://" if s.env == "test" else s.redis_url


limiter = Limiter(key_func=get_remote_address, storage_uri=_storage_uri(),
                  enabled=get_settings().env != "test")
