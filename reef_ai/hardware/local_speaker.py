"""Sound-device speaker drivers: the shared base and the host-audio driver.

``SoundDeviceSpeaker`` holds everything the laptop driver and the amplified
underwater projector (``reef_ai.hardware.pi_speaker.I2SSpeaker``) have in
common: read the WAV, fit it to the requested window, apply a gain, hand it to
PortAudio, and report a :class:`PlaybackHandle`. Subclasses add hardware
concerns (amplifier enable line, calibrated level mapping) by overriding the
``_before_play`` / ``_after_play`` / ``_map_volume`` hooks.

``LaptopSpeaker`` plays through the host's audio output on a dev machine — use
it to *hear* what the platform would broadcast underwater before deploying.

Design choices
--------------
* Blocking by default: ``play`` waits for the stream to drain and reports a
  **measured** ``ended_at``. The experiment loop needs a real end time, or the
  post-playback capture records the station's own stimulus. Pass
  ``blocking=False`` for a fire-and-forget dev-machine preview.
* Looping: restoration windows (minutes) are longer than a single reef clip
  (seconds), so the clip is tiled to fill ``duration_s`` — the same soundscape
  repeated, not silence padding.
* The output device is passed explicitly on every call; the global
  ``sounddevice`` default is never mutated.
* Import of ``sounddevice`` is deferred to construction so the platform still
  imports on headless/CI machines that lack an audio backend.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Union

import numpy as np

from reef_ai.hardware.errors import HardwareError
from reef_ai.hardware.interfaces import PlaybackHandle

# Poll interval when waiting on a stream with a timeout.
_WAIT_POLL_S = 0.05


class SoundDeviceSpeaker:
    """Play soundscapes through a PortAudio output device.

    Parameters
    ----------
    blocking:
        If True (default), ``play`` waits for playback to finish and reports a
        measured end time.
    device:
        sounddevice output device (index or name substring). ``None`` uses the
        system default — acceptable on a dev machine, never on hardware.
    """

    # Real output: the experiment loop must wait for emission to finish and
    # let the water settle before recording the response.
    emits_sound = True

    def __init__(
        self,
        blocking: bool = True,
        device: Optional[Union[int, str]] = None,
    ) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # pragma: no cover - depends on host audio stack
            raise HardwareError(f"{type(self).__name__}: audio backend unavailable ({exc})") from exc

        self._sd = sd
        self.blocking = blocking
        self.device = device
        self._stopped = False

    # -- Speaker protocol ---------------------------------------------------
    def play(self, sound_path: Path, volume: float, duration_s: float) -> PlaybackHandle:
        import soundfile as sf

        sound_path = Path(sound_path)
        gain = self._map_volume(float(volume))

        data, sr = sf.read(str(sound_path), dtype="float32", always_2d=True)
        audio = self._fit_to_duration(data, sr, duration_s) * np.float32(gain)
        audio = self._match_device_channels(audio)
        played_s = len(audio) / sr if sr else 0.0

        self._stopped = False
        self._before_play()
        started = datetime.now(timezone.utc)
        try:
            self._sd.play(audio, sr, device=self.device, blocking=self.blocking)
        except Exception as exc:
            self._after_play()
            raise HardwareError(
                f"{type(self).__name__}: playback failed on device {self.device!r} ({exc})"
            ) from exc

        if self.blocking:
            # Stream has drained: the clock reading is the real end of emission.
            ended = datetime.now(timezone.utc)
            measured = True
            self._after_play()
        else:
            # Nothing was observed; this is a prediction, and the amplifier is
            # left enabled until wait()/stop() is called.
            ended = started + timedelta(seconds=played_s or duration_s)
            measured = False

        return PlaybackHandle(
            sound_path=sound_path,
            volume=float(volume),
            duration_s=float(duration_s),
            started_at=started,
            ended_at=ended,
            requested_duration_s=float(duration_s),
            measured=measured,
        )

    def stop(self) -> None:
        self._stopped = True
        try:
            self._sd.stop()
        finally:
            self._after_play()

    def is_playing(self) -> bool:
        try:
            stream = self._sd.get_stream()
        except Exception:
            # No stream has been opened yet, or it is already closed.
            return False
        return bool(stream is not None and stream.active)

    def wait(self, timeout: Optional[float] = None) -> None:
        """Block until playback finishes, then release the amplifier."""
        try:
            if timeout is None:
                self._sd.wait()
            else:
                deadline = time.monotonic() + max(0.0, timeout)
                while self.is_playing() and time.monotonic() < deadline:
                    time.sleep(_WAIT_POLL_S)
        finally:
            if not self.is_playing():
                self._after_play()

    # -- hooks for hardware subclasses --------------------------------------
    def _map_volume(self, volume: float) -> float:
        """Map a 0..1 request to the digital gain actually applied.

        The base driver is uncalibrated, so the mapping is the identity: the
        ``PlaybackController`` has already clamped ``volume`` to the safety cap.
        """
        return volume

    def _before_play(self) -> None:
        """Called immediately before the stream starts (e.g. enable the amp)."""

    def _after_play(self) -> None:
        """Called once emission has stopped (e.g. mute the amp). Must be idempotent."""

    # -- helpers ------------------------------------------------------------
    def _match_device_channels(self, audio: np.ndarray) -> np.ndarray:
        """Duplicate mono content to stereo when the device will not take mono.

        The reef clip library is mono, but an I2S DAC such as the MAX98357A is
        stereo-only. Handing PortAudio a 1-channel buffer for it either fails
        outright (ALSA: "Channels count non available") or is reinterpreted as
        interleaved stereo — which halves the emission and drops it an octave,
        so the station records a "playback" that never happened as intended.

        Duplicating to both channels also makes the emission independent of the
        MAX98357A's SD_MODE channel select: at a 3.3 V enable it reproduces the
        left channel only, and mono-on-both means that is the content either way.
        """
        if audio.ndim != 2 or audio.shape[1] != 1:
            return audio
        try:
            info = self._sd.query_devices(self.device, "output")
            available = int(info.get("max_output_channels", 1))
        except Exception:  # pragma: no cover - diagnostics only
            return audio
        if available < 2:
            return audio
        return np.repeat(audio, 2, axis=1)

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


class LaptopSpeaker(SoundDeviceSpeaker):
    """Play soundscapes through the host machine's output device (dev only).

    Kept as a distinct name because ``speaker_backend="laptop"`` and
    ``scripts/run_station_cycle.py --speaker laptop`` refer to it. Defaults to
    non-blocking to preserve the original dev-preview behaviour.
    """

    def __init__(
        self,
        blocking: bool = False,
        device: Optional[Union[int, str]] = None,
    ) -> None:
        super().__init__(blocking=blocking, device=device)
