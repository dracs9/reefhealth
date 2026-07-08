"""Real speaker driver: emit soundscapes through the local machine's speakers.

This is the first non-mock ``Speaker`` implementation. It plays a WAV through
the host's default audio output device (the laptop speakers on a dev machine)
using ``sounddevice`` + ``soundfile``. Use it to *hear* what the restoration
platform would broadcast underwater before deploying real hardware.

Design choices
--------------
* Non-blocking by default: ``play`` returns immediately and audio continues in
  the background, matching ``MockSpeaker`` semantics so the station loop is not
  stalled for the (up to 15 min) playback window. Pass ``blocking=True`` to wait.
* Looping: restoration windows (minutes) are longer than a single reef clip
  (seconds), so the clip is tiled to fill ``duration_s`` — the same soundscape
  repeated, not silence padding.
* Volume is a plain linear gain in 0..1; the ``PlaybackController`` has already
  clamped it to the configured safety cap before we see it.
* Import of ``sounddevice`` is deferred to construction so the platform still
  imports on headless/CI machines that lack an audio backend.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from reef_ai.hardware.interfaces import PlaybackHandle


class LaptopSpeaker:
    """Play soundscapes through the host machine's default output device.

    Parameters
    ----------
    blocking:
        If True, ``play`` waits for playback to finish before returning.
    device:
        Optional sounddevice output device (index or name substring). ``None``
        uses the system default (the laptop speakers).
    """

    def __init__(self, blocking: bool = False, device: int | str | None = None) -> None:
        # Import here so a machine without PortAudio can still import reef_ai.
        import sounddevice as sd  # noqa: F401  (validates the backend exists)

        self._sd = sd
        self.blocking = blocking
        self.device = device
        if device is not None:
            sd.default.device = device
        self._stopped = False

    # -- Speaker protocol ---------------------------------------------------
    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        import soundfile as sf

        sound_path = Path(sound_path)
        started = datetime.now(timezone.utc)

        data, sr = sf.read(str(sound_path), dtype="float32", always_2d=True)
        audio = self._fit_to_duration(data, sr, duration_s) * np.float32(volume)

        self._stopped = False
        self._sd.play(audio, sr, device=self.device, blocking=self.blocking)

        # Actual audible length: what we queued (>=0, capped by duration_s).
        played_s = len(audio) / sr if sr else 0.0
        ended = started + timedelta(seconds=played_s if self.blocking else duration_s)
        return PlaybackHandle(
            sound_path=sound_path,
            volume=float(volume),
            duration_s=float(duration_s),
            started_at=started,
            ended_at=ended,
        )

    def stop(self) -> None:
        self._stopped = True
        self._sd.stop()

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _fit_to_duration(data: np.ndarray, sr: int, duration_s: float) -> np.ndarray:
        """Tile (loop) or trim ``data`` to exactly ``duration_s`` seconds."""
        target = int(max(0.0, duration_s) * sr)
        if target == 0 or len(data) == 0:
            return data[:0]
        if len(data) >= target:
            return data[:target]
        reps = int(np.ceil(target / len(data)))
        return np.tile(data, (reps, 1))[:target]
