"""Playback controller.

Emits a chosen soundscape through a ``Speaker`` device, enforcing hard safety
caps (max volume, max duration) and persisting a ``playback_sessions`` row.

Scientific/ethical note: louder and longer are NOT assumed better. Excessive
sound pressure can mask communication and disturb fauna. Volume/duration are
clamped to configured caps, and playback parameters are logged so any observed
response can be related to the exact stimulus delivered.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
            interval_s=params.interval_s,
            freq_band=params.freq_band,
            decision_reason=params.reason,
        )
        return PlaybackResult(session_id=session_id, handle=handle, clamped=clamped)

    def stop(self) -> None:
        self.speaker.stop()
