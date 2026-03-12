from __future__ import annotations

from src.connectors.cisco_duo.ingestors.auth_logs import run_authentication_logs_job
from src.connectors.cisco_duo.ingestors.activity_logs import run_activity_logs_job
from src.connectors.cisco_duo.ingestors.admin_logs import run_administrator_logs_job
from src.core.dedup import LruDeduper


class _FakeState:
    def __init__(self):
        self.hwm = {}

    def get_mintime_ms(self, job_type: str, *, now_ms: int):
        return now_ms - 1000

    def update_high_water_mark(self, job_type: str, last_processed_ms: int):
        self.hwm[job_type] = last_processed_ms


class _FakeKafka:
    def __init__(self):
        self.published = []

    def publish(self, *, topic, key, value):
        self.published.append((topic, key, value))


class _FakeDuo:
    def __init__(self):
        self.calls = []

    def api_json_call_with_metadata(self, method, path, params):
        self.calls.append((method, path, dict(params)))
        if path.endswith("/authentication"):
            return ([{"isotimestamp": "2026-01-01T00:00:00Z", "result": "success", "event_type": "authentication", "txid": "t1"}], {"next_offset": None})
        if path.endswith("/activity"):
            return ([{"ts": "2026-01-01T00:00:00Z", "activity_id": "a1", "action": {"name": "user_update"}, "outcome": {"result": "SUCCESS"}}], {"next_offset": None})
        raise AssertionError("unexpected")

    def api_json_call(self, method, path, params):
        self.calls.append((method, path, dict(params)))
        if path.endswith("/administrator"):
            return [{"timestamp": 1700000000, "action": "x", "object": "y"}]
        raise AssertionError("unexpected")


def test_run_authentication_logs_job_publishes_and_updates_state():
    duo = _FakeDuo()
    st = _FakeState()
    kafka = _FakeKafka()

    run_authentication_logs_job(duo_client=duo, state_manager=st, kafka=kafka)
    assert kafka.published
    assert "authentication_logs" in st.hwm


def test_run_activity_logs_job_dedup_skips_duplicates():
    duo = _FakeDuo()
    st = _FakeState()
    kafka = _FakeKafka()
    deduper = LruDeduper(max_size=10)

    run_activity_logs_job(duo_client=duo, state_manager=st, kafka=kafka, deduper=deduper)
    run_activity_logs_job(duo_client=duo, state_manager=st, kafka=kafka, deduper=deduper)
    assert len(kafka.published) == 1


def test_run_admin_logs_job_publishes_and_updates_state():
    duo = _FakeDuo()
    st = _FakeState()
    kafka = _FakeKafka()

    run_administrator_logs_job(duo_client=duo, state_manager=st, kafka=kafka, deduper=LruDeduper(max_size=10))
    assert kafka.published
    assert "administrator_logs" in st.hwm
