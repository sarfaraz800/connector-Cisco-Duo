import threading

from src.core.scheduler import IngestionScheduler


def test_scheduler_wrapper_skips_when_locked(monkeypatch):
    sched = IngestionScheduler(interval_minutes=10)

    ran = {"count": 0}

    lock = threading.Lock()
    sched._locks["job"] = lock

    def fn():
        ran["count"] += 1

    sched.add_job(job_id="job", func=fn)

    acquired = lock.acquire(blocking=False)
    assert acquired is True

    job = sched._scheduler.get_job("job")
    job.func()

    assert ran["count"] == 0

    lock.release()
