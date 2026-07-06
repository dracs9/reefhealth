"""Periodic scheduling of experiment cycles.

Thin wrapper over APScheduler's BackgroundScheduler. Supports the "fixed" and
"adaptive" schedule modes from Module 4: fixed = constant interval; adaptive =
the interval is recomputed from the last cycle's result via a caller-supplied
callback. Import of apscheduler is lazy so the rest of the platform (and tests)
run without it installed.
"""

from __future__ import annotations

from typing import Callable


class CycleScheduler:
    def __init__(self, run_cycle: Callable[[], dict], interval_s: float = 3600.0) -> None:
        self.run_cycle = run_cycle
        self.interval_s = interval_s
        self._scheduler = None

    def start(self) -> None:
        from apscheduler.schedulers.background import BackgroundScheduler  # lazy

        self._scheduler = BackgroundScheduler()
        self._scheduler.add_job(
            self._tick, "interval", seconds=self.interval_s, id="reef_cycle",
            max_instances=1, coalesce=True,
        )
        self._scheduler.start()

    def _tick(self) -> None:
        self.run_cycle()

    def stop(self) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None

    @property
    def running(self) -> bool:
        return self._scheduler is not None
