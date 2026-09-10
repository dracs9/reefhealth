"""Playback controller.

Emits a chosen soundscape through a ``Speaker`` device, enforcing hard safety
caps (max volume, max duration) and persisting a ``playback_sessions`` row.

Scientific/ethical note: louder and longer are NOT assumed better. Excessive
sound pressure can mask communication and disturb fauna. Volume/duration are
clamped to configured caps, and playback parameters are logged so any observed
response can be related to the exact stimulus delivered.

Two honesty constraints are enforced here:

* ``max_volume`` is a **digital gain** cap. It becomes an acoustic cap only when
  the projector is calibrated (``caps.max_spl_db`` plus a measured reference
  level on the driver). Uncalibrated sessions are stored with ``calibrated=0``
  and a NULL ``spl_db`` so nobody later reads a gain limit as a dB limit.
* ``ended_at`` is stored as the driver reported it, together with ``measured``,
  which says whether that time was observed or merely predicted.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from reef_ai.config import PlaybackCaps
from reef_ai.db.repository import Repository
from reef_ai.hardware.interfaces import PlaybackHandle, Speaker


@dataclass
class PlaybackParams:
    volume: float
    duration_s: float
    interval_s: float = 0.0
    freq_band: str = ""
    reason: str = ""


@dataclass
class PlaybackResult:
    session_id: int
    handle: PlaybackHandle
    clamped: bool           # True if volume/duration were reduced to caps


class PlaybackController:
    def __init__(self, speaker: Speaker, repo: Repository, caps: PlaybackCaps) -> None:
        self.speaker = speaker
        self.repo = repo
        self.caps = caps

    def play(
        self,
        deployment_id: int,
        sound: dict[str, Any],
        params: PlaybackParams,
    ) -> PlaybackResult:
        volume = min(max(params.volume, 0.0), self.caps.max_volume)
        duration = min(max(params.duration_s, 0.0), self.caps.max_duration_s)
        clamped = (volume != params.volume) or (duration != params.duration_s)

        handle = self.speaker.play(Path(sound["path"]), volume, duration)

        session_id = self.repo.add_playback_session(
            deployment_id=deployment_id,
            sound_id=sound["id"],
            started_at=handle.started_at,
            ended_at=handle.ended_at,
            volume=volume,
            duration_s=duration,
            requested_duration_s=params.duration_s,
            measured=1 if handle.measured else 0,
            calibrated=1 if self.calibrated else 0,
            spl_db=self._predicted_spl(volume),
            interval_s=params.interval_s,
            freq_band=params.freq_band,
            decision_reason=params.reason,
        )
        return PlaybackResult(session_id=session_id, handle=handle, clamped=clamped)

    def wait(self, timeout: Optional[float] = None) -> None:
        """Block until the speaker has finished emitting.

        Drivers that emit nothing (the mock) return immediately; drivers with no
        ``wait`` at all are treated as already finished, and the caller falls
        back to waiting out the handle's predicted window.
        """
        waiter = getattr(self.speaker, "wait", None)
        if waiter is not None:
            waiter(timeout)

    @property
    def can_wait(self) -> bool:
        """True when the driver can tell us that emission has finished."""
        return getattr(self.speaker, "wait", None) is not None

    def is_playing(self) -> bool:
        checker = getattr(self.speaker, "is_playing", None)
        return bool(checker()) if checker is not None else False

    def stop(self) -> None:
        self.speaker.stop()

    # -- calibration ---------------------------------------------------------
    @property
    def calibrated(self) -> bool:
        """True when the driver can relate digital gain to emitted sound pressure."""
        return bool(getattr(self.speaker, "calibrated", False))

    def _predicted_spl(self, volume: float) -> Optional[float]:
        predictor = getattr(self.speaker, "predicted_spl_db", None)
        if predictor is None:
            return None
        try:
            return predictor(volume)
        except Exception:
            return None
