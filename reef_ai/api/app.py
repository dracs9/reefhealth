"""FastAPI application (JSON only).

Exposes the station lifecycle: capture, assess, playback, run experiment cycles,
and read history/status. The dashboard (deferred) will be built against these
endpoints. Interactive docs are available at ``/docs``.

Run:
    .\\.venv\\Scripts\\python.exe -m uvicorn reef_ai.api.app:app --reload
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException

from reef_ai.api.schemas import (
    CaptureRequest,
    EstimateRequest,
    PlaybackStartRequest,
    RunCycleRequest,
    UploadRequest,
)
from reef_ai.config import PlatformConfig
from reef_ai.playback.controller import PlaybackParams
from reef_ai.experiments.report import build_report
from reef_ai.station import Station, build_station

app = FastAPI(
    title="AI Reef Restoration System",
    version="0.1.0",
    description=(
        "Autonomous acoustic reef-restoration platform. Reports measurable "
        "acoustic OBSERVATIONS only — never claims that sound restored a reef."
    ),
)

_station: Optional[Station] = None


def get_station() -> Station:
    global _station
    if _station is None:
        _station = build_station(PlatformConfig())
    return _station


@app.get("/status")
def status() -> dict[str, Any]:
    st = get_station()
    latest = st.repo.latest_health(st.deployment_id)
    return {
        "deployment_id": st.cfg.deployment_id,
        "site": st.cfg.site_name,
        "assessor_backend": st.cfg.assessor_backend,
        "sounds_in_library": st.library.count(),
        "n_experiments": len(st.repo.list_experiments(limit=100000)),
        "latest_health": latest,
    }


# --- recordings -----------------------------------------------------------
@app.post("/recordings/start")
def start_recording(req: CaptureRequest) -> dict[str, Any]:
    st = get_station()
    ref = st.recorder.record(req.seconds, mode=req.mode, trigger_reason=req.trigger_reason)
    return {
        "recording_id": ref.recording_id,
        "path": ref.path,
        "duration_s": ref.duration_s,
        "sample_rate": ref.sample_rate,
        "env": ref.env,
        # Capture provenance: clipping, dropped frames, and whether the levels
        # mean anything in absolute terms. NULL for drivers that cannot report.
        "capture": ref.capture.as_db_kwargs() if ref.capture is not None else None,
    }


@app.post("/recordings/upload")
def upload_recording(req: UploadRequest) -> dict[str, Any]:
    st = get_station()
    path = Path(req.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"file not found: {path}")
    rec_id = st.repo.add_recording(
        deployment_id=st.deployment_id,
        path=str(path),
        duration_s=req.seconds,
        sample_rate=st.cfg.capture.sample_rate,
        mode="event",
        trigger_reason="upload",
    )
    out: dict[str, Any] = {"recording_id": rec_id, "path": str(path)}
    if req.assess:
        est = st.assessor.assess(path)
        st.repo.add_health_estimate(rec_id, est.as_db_kwargs())
        out["health_estimate"] = est.as_db_kwargs()
        out["validated"] = est.is_validated
    return out


# --- health ---------------------------------------------------------------
@app.post("/health/estimate")
def estimate(req: EstimateRequest) -> dict[str, Any]:
    st = get_station()
    if req.path:
        path = Path(req.path)
    elif req.recording_id is not None:
        rec = st.repo.get_recording(req.recording_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="recording not found")
        path = Path(rec["path"])
    else:
        raise HTTPException(status_code=422, detail="provide recording_id or path")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"file not found: {path}")
    est = st.assessor.assess(path)
    return {
        **est.as_db_kwargs(),
        "validated": est.is_validated,
        "note": (
            "Validated cross-site health model."
            if est.is_validated
            else "HEURISTIC stand-in — not a validated health score."
        ),
    }


# --- playback -------------------------------------------------------------
@app.post("/playback/start")
def start_playback(req: PlaybackStartRequest) -> dict[str, Any]:
    st = get_station()
    if req.sound_id is not None:
        sound = st.library.get(req.sound_id)
    else:
        sound = st.library.select(category=req.category)
    if sound is None:
        raise HTTPException(status_code=404, detail="no matching sound in library")
    caps = st.cfg.playback
    result = st.controller.play(
        deployment_id=st.deployment_id,
        sound=sound,
        params=PlaybackParams(
            volume=req.volume if req.volume is not None else caps.default_volume,
            duration_s=req.duration_s if req.duration_s is not None else caps.default_duration_s,
            reason="manual API playback",
        ),
    )
    return {
        "session_id": result.session_id,
        "sound": sound["name"],
        "volume_clamped": result.clamped,
        "duration_s": result.handle.duration_s,
        "volume": result.handle.volume,
    }


@app.post("/playback/stop")
def stop_playback() -> dict[str, Any]:
    get_station().controller.stop()
    return {"stopped": True}


@app.get("/playback/history")
def playback_history(limit: int = 100) -> list[dict[str, Any]]:
    return get_station().repo.list_playback_sessions(limit=limit)


# --- sounds ---------------------------------------------------------------
@app.get("/sounds")
def sounds(category: Optional[str] = None) -> list[dict[str, Any]]:
    st = get_station()
    return st.library.by_category(category) if category else st.library.all()


# --- experiments ----------------------------------------------------------
@app.post("/experiments/run-cycle")
def run_cycle(req: RunCycleRequest) -> dict[str, Any]:
    return get_station().runner.run_cycle(now_hour=req.now_hour)


@app.get("/experiments")
def list_experiments(limit: int = 100) -> list[dict[str, Any]]:
    return get_station().repo.list_experiments(limit=limit)


@app.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: int) -> dict[str, Any]:
    st = get_station()
    exp = st.repo.get_experiment(experiment_id)
    if exp is None:
        raise HTTPException(status_code=404, detail="experiment not found")
    have_controls = any(
        e.get("is_control") for e in st.repo.list_experiments(limit=100000)
    )
    exp["report"] = build_report(exp, exp.get("responses", []), have_controls=have_controls)
    return exp
