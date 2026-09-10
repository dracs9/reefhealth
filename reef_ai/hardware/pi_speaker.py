"""Amplified underwater projector driver (Raspberry Pi + MAX98357A).

The MAX98357A is an I2S DAC + class-D amplifier; on the Pi it presents as an
ALSA playback device, so the audio path is the same PortAudio call the laptop
driver makes. What is different is everything around it:

* **Explicit device selection.** Never the system default — on a Pi the default
  can be HDMI, and a station that thinks it is broadcasting while the projector
  is silent produces before/after data with no stimulus in it.
* **Amplifier enable line.** The MAX98357A ``SD`` pin is driven from a GPIO so
  the amp is powered down between sessions, hard-muted on fault, and — via an
  ``atexit`` hook — muted if the process dies mid-playback instead of being left
  driving a transducer at live animals.
* **Blocking playback.** Required: a measured end time is what lets the
  experiment loop wait before recording the reef's response.
* **Calibrated level.** With a measured SPL reference the requested 0..1 volume
  maps to a sound-pressure-anchored gain; without one the mapping stays a bare
  digital gain and the session is recorded uncalibrated.

``gpiozero`` is imported at construction so the module still imports off-Pi.
"""

from __future__ import annotations

import atexit
import logging
import weakref
from typing import Optional

from reef_ai.config import SpeakerConfig
from reef_ai.hardware.calibration import gain_to_spl, spl_cap_to_gain
from reef_ai.hardware.errors import HardwareError
from reef_ai.hardware.local_speaker import SoundDeviceSpeaker

logger = logging.getLogger("reef_ai.hardware.pi_speaker")


class AmpEnable:
    """The MAX98357A shutdown (SD) line, held low unless we are emitting.

    Constructed muted, and registered with ``atexit`` so an interpreter exit —
    including an unhandled exception — de-asserts the line. This is the
    fail-safe mute: if the station process dies mid-playback, the amplifier
    stops driving rather than running until the battery is flat.
    """

    def __init__(self, pin: int, active_high: bool = True) -> None:
        try:
            # Pi-only, and deliberately absent on the dev machine — the except
            # branch below is the supported path there.
            from gpiozero import DigitalOutputDevice  # pyright: ignore[reportMissingImports]
        except Exception as exc:  # pragma: no cover - off-Pi
            raise HardwareError(
                f"AmpEnable: gpiozero unavailable, cannot control amp on pin {pin} ({exc}). "
                "Refusing to drive an amplifier with no mute control."
            ) from exc

        try:
            self._dev = DigitalOutputDevice(
                pin, active_high=active_high, initial_value=False
            )
        except Exception as exc:
            raise HardwareError(f"AmpEnable: cannot claim GPIO pin {pin} ({exc})") from exc

        self.pin = pin
        self._closed = False
        # weakref so the atexit hook never keeps a dead station alive.
        ref = weakref.ref(self)
        atexit.register(lambda: (lambda s: s.disable() if s is not None else None)(ref()))

    def enable(self) -> None:
        if not self._closed:
            self._dev.on()

    def disable(self) -> None:
        if not self._closed:
            try:
                self._dev.off()
            except Exception:  # pragma: no cover - GPIO already torn down
                pass

    def is_enabled(self) -> bool:
        return bool(not self._closed and self._dev.value)

    def close(self) -> None:
        self.disable()
        self._closed = True
        try:
            self._dev.close()
        except Exception:  # pragma: no cover
            pass


class I2SSpeaker(SoundDeviceSpeaker):
    """Underwater projector behind an I2S amplifier with a GPIO mute line."""

    def __init__(
        self,
        cfg: Optional[SpeakerConfig] = None,
        max_spl_db: Optional[float] = None,
    ) -> None:
        cfg = cfg or SpeakerConfig()
        if cfg.amp_enable_pin is not None and not cfg.blocking:
            raise HardwareError(
                "I2SSpeaker: hardware.speaker.blocking must be true when an "
                "amp_enable_pin is configured — a non-blocking play cannot know "
                "when to mute the amplifier, so it would be left driving."
            )
        if cfg.device is None:
            logger.warning(
                "I2SSpeaker: no output device configured; falling back to the system "
                "default, which on a Pi may be HDMI rather than the MAX98357A. "
                "Set hardware.speaker.device explicitly."
            )

        super().__init__(blocking=cfg.blocking, device=cfg.device)
        self.cfg = cfg
        self.max_spl_db = max_spl_db
        self.amp: Optional[AmpEnable] = (
            AmpEnable(cfg.amp_enable_pin, cfg.amp_enable_active_high)
            if cfg.amp_enable_pin is not None
            else None
        )
        if self.amp is None:
            logger.warning(
                "I2SSpeaker: no amp_enable_pin configured — the amplifier cannot be "
                "muted between sessions or on fault."
            )
        # Explicit mute-on-startup: never assume the pin's power-on state.
        self._after_play()

    @property
    def calibrated(self) -> bool:
        """True when emitted level is anchored to a measured SPL at 1 m."""
        return self.cfg.calibration_spl_db_at_1m is not None

    def predicted_spl_db(self, volume: float) -> Optional[float]:
        """Predicted emitted SPL at 1 m for a request, or None if uncalibrated."""
        return gain_to_spl(
            self._map_volume(volume),
            self.cfg.calibration_spl_db_at_1m,
            self.cfg.calibration_gain,
        )

    # -- SoundDeviceSpeaker hooks -------------------------------------------
    def _map_volume(self, volume: float) -> float:
        """Clamp the digital gain to the calibrated max-SPL cap when we have one.

        Uncalibrated, this is the identity — and the caller records the session
        as uncalibrated, because clamping a digital gain does not cap acoustic
        output.
        """
        gain = max(0.0, min(1.0, float(volume)))
        cap = spl_cap_to_gain(
            self.max_spl_db,
            self.cfg.calibration_spl_db_at_1m,
            self.cfg.calibration_gain,
        )
        if cap is None:
            return gain
        if gain > cap:
            logger.info(
                "I2SSpeaker: gain %.3f exceeds the %.1f dB re 1 uPa cap; clamped to %.3f",
                gain,
                self.max_spl_db,
                cap,
            )
        return min(gain, cap)

    def _before_play(self) -> None:
        if self.amp is not None:
            self.amp.enable()
            if self.cfg.amp_warmup_s > 0:
                import time

                time.sleep(self.cfg.amp_warmup_s)

    def _after_play(self) -> None:
        if self.amp is not None:
            self.amp.disable()

    def close(self) -> None:
        """Release the GPIO line (mutes on the way out)."""
        if self.amp is not None:
            self.amp.close()
