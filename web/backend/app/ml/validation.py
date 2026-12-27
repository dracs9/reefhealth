"""Upload validation: extension, magic bytes, size, duration.

Errors are ``UploadRejected`` with a message written for the end user; the
worker stores it verbatim in ``Analysis.error``.
"""

from __future__ import annotations

from pathlib import Path

import soundfile as sf

ALLOWED_EXTENSIONS = {".wav", ".flac", ".aif", ".aiff", ".mp3"}


class UploadRejected(ValueError):
    pass


def sniff_format(head: bytes) -> str | None:
    """Identify an audio container from its first bytes."""
    if len(head) >= 12 and head[:4] in (b"RIFF", b"RF64") and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"fLaC":
        return "flac"
    if len(head) >= 12 and head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
        return "aiff"
    if head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    return None


def check_extension(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadRejected(
            f"Unsupported file type '{ext or 'none'}'. Upload .wav, .flac, .aiff or .mp3."
        )


def validate_file(path: Path, max_bytes: int, min_duration_s: float) -> tuple[str, float, int]:
    """Return (format, duration_s, sample_rate) or raise UploadRejected."""
    size = path.stat().st_size
    if size == 0:
        raise UploadRejected("The uploaded file is empty.")
    if size > max_bytes:
        raise UploadRejected(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    with path.open("rb") as fh:
        fmt = sniff_format(fh.read(12))
    if fmt is None:
        raise UploadRejected(
            "This doesn't look like an audio file (WAV, FLAC, AIFF or MP3). "
            "Check that the file isn't corrupted or renamed."
        )
    try:
        info = sf.info(str(path))
    except Exception as exc:  # libsndfile error text is not user-facing
        raise UploadRejected(
            f"The {fmt.upper()} file could not be decoded. Try exporting it as 16- or "
            "24-bit WAV."
        ) from exc
    if info.duration < min_duration_s:
        raise UploadRejected(
            f"The recording is {info.duration:.1f} s long; at least {min_duration_s:.0f} s "
            "is needed (one analysis segment)."
        )
    return fmt, float(info.duration), int(info.samplerate)
