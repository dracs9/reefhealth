from __future__ import annotations

import re
import time
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app.auth.deps import current_user
from app.db.models import User
from app.ml.validation import UploadRejected, check_extension
from app.schemas import PresignIn, PresignOut
from app.settings import get_settings
from app.storage.base import get_storage
from app.storage.local import LocalStorage, verify_signature

router = APIRouter(prefix="/uploads", tags=["uploads"])

_CHUNK = 1024 * 1024


def safe_filename(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "recording"
    return name[-120:]


def new_object_key(user_id: str, filename: str) -> str:
    return f"uploads/{user_id}/{uuid.uuid4()}/{safe_filename(filename)}"


@router.post("/presign", response_model=PresignOut)
def presign(body: PresignIn, user: User = Depends(current_user)) -> PresignOut:
    s = get_settings()
    try:
        check_extension(body.filename)
    except UploadRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if body.size_bytes > s.max_upload_bytes:
        raise HTTPException(status_code=413,
                            detail=f"Files up to {s.max_upload_bytes // (1024 * 1024)} MB are accepted.")
    key = new_object_key(user.id, body.filename)
    url, fields = get_storage().presign_upload(key, s.max_upload_bytes)
    return PresignOut(upload_url=url, fields=fields, object_key=key, max_bytes=s.max_upload_bytes)


# --- local-storage fallback (mimics S3 presigned POST / GET) ---------------
def _local() -> LocalStorage:
    storage = get_storage()
    if not isinstance(storage, LocalStorage):
        raise HTTPException(status_code=404, detail="Not found.")
    return storage


@router.post("/local", status_code=204)
async def local_upload(
    key: str = Form(...), expires: str = Form(...), max_bytes: str = Form(...),
    signature: str = Form(...), file: UploadFile = File(...),
) -> Response:
    storage = _local()
    if int(expires) < time.time() or not verify_signature(signature, "put", key, expires, max_bytes):
        raise HTTPException(status_code=403, detail="Upload link is invalid or has expired.")
    dest = storage.path(key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with dest.open("wb") as out:
        while chunk := await file.read(_CHUNK):
            written += len(chunk)
            if written > int(max_bytes):
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="File is too large.")
            out.write(chunk)
    return Response(status_code=204)


@router.get("/local/{key:path}")
def local_download(key: str, expires: str, signature: str) -> FileResponse:
    storage = _local()
    if int(expires) < time.time() or not verify_signature(signature, "get", key, expires):
        raise HTTPException(status_code=403, detail="Link is invalid or has expired.")
    path = storage.path(key)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(path)
