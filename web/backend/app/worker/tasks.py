"""Background analysis job."""

from __future__ import annotations

import logging
import tempfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from app.db.models import Analysis, Segment
from app.db.session import get_sessionmaker
from app.ml.inference import ModelRegistry, analyze
from app.ml.validation import UploadRejected, validate_file
from app.settings import get_settings
from app.storage.base import get_storage
from app.worker.celery_app import celery

log = logging.getLogger("marine.worker")


@lru_cache
def registry() -> ModelRegistry:
    return ModelRegistry(get_settings().health_estimator_name)


def run_analysis(analysis_id: str) -> None:
    """Run one analysis end to end. Never raises; failures land in ``error``."""
    s = get_settings()
    storage = get_storage()
    db = get_sessionmaker()()
    try:
        a = db.get(Analysis, analysis_id)
        if a is None:
            log.warning("analysis %s vanished before it ran", analysis_id)
            return
        a.status, a.stage, a.error = "processing", "uploaded", None
        db.commit()

        def progress(stage: str) -> None:
            a.stage = stage
            db.commit()

        rec = a.recording
        with tempfile.TemporaryDirectory(prefix="marine-") as tmp:
            local = Path(tmp) / f"audio{Path(rec.filename).suffix.lower()}"
            try:
                storage.download_to(rec.object_key, local)
            except Exception as exc:
                raise UploadRejected("The uploaded file could not be found in storage. "
                                     "Please upload it again.") from exc
            _fmt, duration, sr = validate_file(local, s.max_upload_bytes, s.min_duration_s)
            rec.duration_s, rec.sample_rate = duration, sr
            rec.size_bytes = local.stat().st_size
            db.commit()

            result = analyze(local, a.model, registry(), progress)  # type: ignore[arg-type]

        spec_key = f"spectrograms/{a.owner_id}/{a.id}.png"
        storage.put_bytes(spec_key, result.spectrogram_png, "image/png")

        a.segments = [Segment(index=sg.index, start_s=sg.start_s,
                              predicted_class=sg.predicted_class,
                              probabilities=sg.probabilities, health_score=sg.health_score,
                              indicators=sg.indicators) for sg in result.segments]
        a.model_version = result.model_version
        a.validated = result.validated
        a.predicted_class = result.predicted_class
        a.probabilities = result.probabilities
        a.health_score = result.health_score
        a.indicators = result.indicators
        a.band_energy = result.band_energy
        a.soundscape = result.soundscape
        a.domain_check = result.domain_check
        a.spectrogram_key = spec_key
        a.spectrogram_meta = result.spectrogram_meta
        a.status, a.stage = "done", "done"
        a.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        if isinstance(exc, (UploadRejected, ValueError, RuntimeError)):
            message = str(exc)
        else:
            log.exception("analysis %s failed", analysis_id)
            message = ("The analysis failed unexpectedly. The error has been logged; "
                       "try again, or contact us if it keeps happening.")
        a = db.get(Analysis, analysis_id)
        if a is not None:
            a.status, a.error = "failed", message
            a.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


@celery.task(name="marine.run_analysis")
def run_analysis_task(analysis_id: str) -> None:
    run_analysis(analysis_id)


def enqueue(analysis_id: str) -> None:
    if get_settings().task_always_eager:
        run_analysis(analysis_id)
    else:
        run_analysis_task.delay(analysis_id)
