from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler


logger = logging.getLogger(__name__)


class IngestionScheduler:
    def __init__(self, *, interval_minutes: int):
        self._interval_minutes = interval_minutes
        self._scheduler = BackgroundScheduler()
        self._locks: dict[str, threading.Lock] = {
            "authentication_logs": threading.Lock(),
            "activity_logs": threading.Lock(),
            "administrator_logs": threading.Lock(),
        }

    def add_job(self, *, job_id: str, func: Callable[[], None]) -> None:
        if job_id not in self._locks:
            self._locks[job_id] = threading.Lock()

        lock = self._locks[job_id]

        def _wrapped() -> None:
            acquired = lock.acquire(blocking=False)
            if not acquired:
                logger.warning(
                    "Skipping ingestion job because previous run is still active",
                    extra={"event": "job_skipped", "data": {"job_id": job_id}},
                )
                return
            try:
                func()
            finally:
                lock.release()

        self._scheduler.add_job(
            _wrapped,
            trigger="interval",
            minutes=self._interval_minutes,
            id=job_id,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60,
        )

    def start(self) -> None:
        self._scheduler.start()

    def shutdown(self, *, wait: bool = True) -> None:
        self._scheduler.shutdown(wait=wait)
