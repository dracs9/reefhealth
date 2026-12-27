from __future__ import annotations

from fastapi import APIRouter

from app.ml.inference import full_model_status
from app.schemas import ModelInfo
from app.settings import get_settings

router = APIRouter(tags=["models"])


def available_models() -> list[ModelInfo]:
    full_ok, why = full_model_status(get_settings().health_estimator_name)
    return [
        ModelInfo(
            id="fast", label="Fast",
            description="Acoustic indices only. Seconds per minute of audio. "
                        "Heuristic score — not validated.",
            validated=False, available=True,
        ),
        ModelInfo(
            id="full", label="Full",
            description="SurfPerch embeddings + ReefSet sound-event detector + health model. "
                        "Validated sound-event profile; experimental health score.",
            validated=False, available=full_ok, unavailable_reason=why,
        ),
    ]


@router.get("/models", response_model=list[ModelInfo])
def models() -> list[ModelInfo]:
    return available_models()
