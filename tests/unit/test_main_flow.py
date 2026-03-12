from __future__ import annotations

import types
import sys

import src.main as main_mod
from src.config import Settings


class _FakeServer:
    def __init__(self, config):
        self.config = config
        self.should_exit = False

    def run(self):
        return None


class _FakeScheduler:
    def __init__(self, interval_minutes):
        self.interval_minutes = interval_minutes
        self.jobs = []
        self.started = False
        self.shutdown_called = False

    def add_job(self, job_id, func):
        self.jobs.append((job_id, func))

    def start(self):
        self.started = True

    def shutdown(self, wait=True):
        self.shutdown_called = True


class _FakeShutdown:
    def __init__(self):
        self._exit = 0

    @classmethod
    def create(cls):
        return cls()

    def install_signal_handlers(self):
        return None

    def wait(self):
        return None

    def initiate(self, *, exit_code: int):
        self._exit = exit_code

    @property
    def exit_code(self):
        return self._exit


class _FakeKafka:
    def __init__(self, cfg):
        self.cfg = cfg
        self.flushed = False
        self.closed = False

    def flush(self, timeout_seconds=10):
        self.flushed = True

    def close(self):
        self.closed = True


class _FakeDuo:
    @classmethod
    def from_settings(cls, settings):
        return cls()


class _FakeValidator:
    def __init__(self, duo_client):
        self.duo_client = duo_client

    def validate_startup_credentials(self):
        return None


def test_main_happy_path_exits_zero(monkeypatch):
    # settings
    monkeypatch.setattr(
        main_mod,
        "load_settings",
        lambda: Settings(
            DUO_INTEGRATION_KEY="ikey",
            DUO_SECRET_KEY="skey",
            DUO_API_HOSTNAME="api.example.com",
            CONNECTOR_API_KEY="k",
        ),
    )

    monkeypatch.setattr(main_mod, "ShutdownHandler", _FakeShutdown)
    monkeypatch.setattr(main_mod, "KafkaPublisher", _FakeKafka)
    monkeypatch.setattr(main_mod, "DuoClient", _FakeDuo)
    monkeypatch.setattr(main_mod, "CredentialValidator", _FakeValidator)
    monkeypatch.setattr(main_mod, "IngestionScheduler", _FakeScheduler)

    # provide stub ingestor modules for the imports inside main()
    stub_auth = types.SimpleNamespace(run_authentication_logs_job=lambda **kwargs: None)
    stub_act = types.SimpleNamespace(run_activity_logs_job=lambda **kwargs: None)
    stub_adm = types.SimpleNamespace(run_administrator_logs_job=lambda **kwargs: None)
    monkeypatch.setitem(sys.modules, "src.connectors.cisco_duo.ingestors.auth_logs", stub_auth)
    monkeypatch.setitem(sys.modules, "src.connectors.cisco_duo.ingestors.activity_logs", stub_act)
    monkeypatch.setitem(sys.modules, "src.connectors.cisco_duo.ingestors.admin_logs", stub_adm)

    # patch module imports done inside main()
    monkeypatch.setattr(
        main_mod,
        "create_app",
        lambda **kwargs: object(),
    )

    import uvicorn

    monkeypatch.setattr(uvicorn, "Server", _FakeServer)
    monkeypatch.setattr(uvicorn, "Config", lambda app, host, port, log_level: types.SimpleNamespace())

    # prevent thread from running
    class _FakeThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            return None

        def join(self, timeout=None):
            return None

    monkeypatch.setattr(main_mod.threading, "Thread", _FakeThread)

    rc = main_mod.main()
    assert rc == 0
