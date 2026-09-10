"""Real environmental sensors for the Pi station.

The current BOM (docs/Hardware.md) carries exactly one sensor: a waterproof
DS18B20 temperature probe on the 1-Wire bus. There is no pressure sensor, no
GPS and no battery-voltage ADC, so ``depth_m``, ``gps_lat``, ``gps_lon`` and
``battery_v`` are returned as ``None``.

That is the point, not a gap. ``MockSensorArray`` invents all four, and a
plausible-looking synthetic depth in the ``environment`` table is worse than an
empty column: nobody can tell it from a measurement. Every ``EnvReading`` field
is Optional precisely so a partial sensor set is representable.

DS18B20 wiring: data on GPIO4 (BCM) with a 4.7k pull-up to 3V3, and
``dtoverlay=w1-gpio`` in ``/boot/firmware/config.txt``. Each probe appears as
``/sys/bus/w1/devices/28-*/w1_slave``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from reef_ai.config import SensorConfig
from reef_ai.hardware.errors import HardwareError
from reef_ai.hardware.interfaces import EnvReading

logger = logging.getLogger("reef_ai.hardware.pi_sensors")

# DS18B20 devices enumerate with a 28- family prefix on the 1-Wire bus.
_DS18B20_GLOB = "28-*"

# The sensor's own out-of-range/error reading.
_DS18B20_ERROR_MILLI_C = 85000


class PiSensorArray:
    """Read the station's physical sensors, reporting None for absent hardware."""

    def __init__(self, cfg: Optional[SensorConfig] = None) -> None:
        self.cfg = cfg or SensorConfig()
        self.w1_root = Path(self.cfg.w1_root)
        self.probe_path = self._resolve_probe()

        for name, value in (
            ("depth_source", self.cfg.depth_source),
            ("gps_source", self.cfg.gps_source),
            ("battery_adc", self.cfg.battery_adc),
        ):
            if value:
                logger.warning(
                    "PiSensorArray: %s=%r is configured but no driver implements it; "
                    "that field will stay None",
                    name,
                    value,
                )

    # -- SensorArray protocol ------------------------------------------------
    def read(self) -> EnvReading:
        return EnvReading(
            temperature_c=self.read_temperature_c(),
            # No pressure sensor, GPS or battery monitor on this build.
            depth_m=None,
            gps_lat=None,
            gps_lon=None,
            battery_v=None,
        )

    def read_temperature_c(self) -> Optional[float]:
        """Read the DS18B20, or None if it is absent or the CRC fails."""
        if self.probe_path is None:
            return None
        try:
            text = self.probe_path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("DS18B20 %s: read failed (%s)", self.probe_path, exc)
            return None
        return self._parse_w1_slave(text, str(self.probe_path))

    def selftest(self) -> dict[str, object]:
        """Report which sensors answered, for the hardware selftest script."""
        temp = self.read_temperature_c()
        return {
            "ds18b20_path": str(self.probe_path) if self.probe_path else None,
            "temperature_c": temp,
            "temperature_ok": temp is not None,
            "depth_m": None,
            "gps": None,
            "battery_v": None,
            "absent": ["depth", "gps", "battery"],
        }

    # -- internals -----------------------------------------------------------
    def _resolve_probe(self) -> Optional[Path]:
        """Locate the configured DS18B20, or autodetect the first one present."""
        if self.cfg.ds18b20_id:
            path = self.w1_root / self.cfg.ds18b20_id / "w1_slave"
            if not path.exists():
                raise HardwareError(
                    f"PiSensorArray: DS18B20 {self.cfg.ds18b20_id!r} not found at {path}. "
                    "Check wiring and that dtoverlay=w1-gpio is enabled."
                )
            return path

        if not self.w1_root.exists():
            logger.warning(
                "PiSensorArray: 1-Wire bus %s not present; temperature will be None. "
                "Enable dtoverlay=w1-gpio to use the DS18B20.",
                self.w1_root,
            )
            return None

        for candidate in sorted(self.w1_root.glob(_DS18B20_GLOB)):
            probe = candidate / "w1_slave"
            if probe.exists():
                logger.info("PiSensorArray: using DS18B20 %s", candidate.name)
                return probe

        logger.warning(
            "PiSensorArray: no DS18B20 (%s) on %s; temperature will be None",
            _DS18B20_GLOB,
            self.w1_root,
        )
        return None

    @staticmethod
    def _parse_w1_slave(text: str, source: str) -> Optional[float]:
        """Parse a w1_slave payload, honouring the CRC line.

        Format::

            xx xx .. : crc=xx YES
            xx xx .. t=28125

        A ``NO`` on the first line means the CRC failed — the reading is
        garbage and must be discarded, not rounded into the database.
        """
        lines = text.strip().splitlines()
        if len(lines) < 2:
            logger.warning("DS18B20 %s: short payload %r", source, text[:60])
            return None
        if not lines[0].rstrip().endswith("YES"):
            logger.warning("DS18B20 %s: CRC check failed; discarding reading", source)
            return None
        marker = lines[1].find("t=")
        if marker < 0:
            logger.warning("DS18B20 %s: no temperature field in %r", source, lines[1][:60])
            return None
        try:
            milli_c = int(lines[1][marker + 2:])
        except ValueError:
            logger.warning("DS18B20 %s: unparseable temperature %r", source, lines[1][:60])
            return None
        if milli_c == _DS18B20_ERROR_MILLI_C:
            logger.warning("DS18B20 %s: returned its 85 C power-on error value", source)
            return None
        return round(milli_c / 1000.0, 3)
