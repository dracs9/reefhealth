"""Object storage interface. Backends: S3-compatible (RustFS, MinIO, AWS) and local disk."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    def presign_upload(self, key: str, max_bytes: int) -> tuple[str, dict[str, str]]:
        """Return (url, form fields) for a browser multipart POST capped at max_bytes."""
        ...

    def presigned_get(self, key: str, expires_s: int = 3600) -> str: ...

    def size(self, key: str) -> int | None:
        """Object size in bytes, or None if it does not exist."""
        ...

    def download_to(self, key: str, dest: Path) -> None: ...

    def put_file(self, key: str, src: Path, content_type: str) -> None: ...

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    def get_bytes(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


@lru_cache
def get_storage() -> Storage:
    from app.settings import get_settings

    s = get_settings()
    if s.storage_backend == "local":
        from app.storage.local import LocalStorage

        return LocalStorage(s.local_storage_dir)
    from app.storage.s3 import S3Storage

    return S3Storage()
