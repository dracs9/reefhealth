"""Local-disk storage fallback.

Mimics S3 presigned POST/GET with HMAC-signed, expiring tokens served by
``app.routers.uploads`` so the frontend upload code is identical for both
backends.
"""

from __future__ import annotations

import hashlib
import hmac
import shutil
import time
from pathlib import Path
from urllib.parse import quote

from app.settings import get_settings


def _sign(*parts: str) -> str:
    msg = "|".join(parts).encode()
    return hmac.new(get_settings().jwt_secret.encode(), msg, hashlib.sha256).hexdigest()


def verify_signature(signature: str, *parts: str) -> bool:
    return hmac.compare_digest(signature, _sign(*parts))


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError(f"invalid storage key: {key}")
        return p

    def presign_upload(self, key: str, max_bytes: int) -> tuple[str, dict[str, str]]:
        expires = str(int(time.time()) + 3600)
        fields = {"key": key, "expires": expires, "max_bytes": str(max_bytes),
                  "signature": _sign("put", key, expires, str(max_bytes))}
        return f"{get_settings().public_api_base}/uploads/local", fields

    def presigned_get(self, key: str, expires_s: int = 3600) -> str:
        expires = str(int(time.time()) + expires_s)
        sig = _sign("get", key, expires)
        return (f"{get_settings().public_api_base}/uploads/local/{quote(key)}"
                f"?expires={expires}&signature={sig}")

    def size(self, key: str) -> int | None:
        p = self.path(key)
        return p.stat().st_size if p.exists() else None

    def download_to(self, key: str, dest: Path) -> None:
        shutil.copyfile(self.path(key), dest)

    def put_file(self, key: str, src: Path, content_type: str) -> None:
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, p)

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get_bytes(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)
