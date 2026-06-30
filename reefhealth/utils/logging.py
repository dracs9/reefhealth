"""Lightweight, consistent logging."""

from __future__ import annotations

import logging
import sys

_CONFIGURED = False


def get_logger(name: str = "reefhealth", level: int = logging.INFO) -> logging.Logger:
    """Return a module logger, configuring a stream handler once per process."""
    global _CONFIGURED
    if not _CONFIGURED:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                              datefmt="%H:%M:%S")
        )
        root = logging.getLogger("reefhealth")
        root.addHandler(handler)
        root.setLevel(level)
        root.propagate = False
        _CONFIGURED = True
    return logging.getLogger(name if name.startswith("reefhealth") else f"reefhealth.{name}")
