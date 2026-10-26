"""Celery app. Models load once per worker process, not per job.

    celery -A app.worker.celery_app worker --pool=solo -l info

``--pool=solo`` everywhere: it works natively on Windows, and one job at a time
is right for a process holding a TensorFlow model. Scale with more workers.
"""

from __future__ import annotations

from celery import Celery
from celery.signals import worker_init

from app.settings import get_settings

_s = get_settings()

celery = Celery("marine", broker=_s.redis_url, backend=None, include=["app.worker.tasks"])
celery.conf.update(
    task_always_eager=_s.task_always_eager,
    task_eager_propagates=False,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 60,
    broker_connection_retry_on_startup=True,
)


@worker_init.connect
def _load_models(**_kwargs) -> None:
    from app.worker.tasks import registry

    registry().warm_up()
