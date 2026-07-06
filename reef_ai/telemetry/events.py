"""Structured event log.

MVP stub: emits events to the stdlib logger. A later revision can also persist
events to a table and stream them to a dashboard. Kept behind a tiny interface
so call sites don't change when persistence is added.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("reef_ai.telemetry")


def emit(event: str, **fields: Any) -> dict[str, Any]:
    """Emit a structured event; returns the event dict (for tests / API)."""
    record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    logger.info("event=%s %s", event, fields)
    return record
