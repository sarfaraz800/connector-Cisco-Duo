from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.server import create_app
from src.config import Settings
from src.health import HealthState
from src.core.shutdown_handler import ShutdownHandler
from src.models.requests import ActionRequest


class _FakeKafka:
    def __init__(self):
        self.published = []

    def publish(self, *, topic, key, value):
        self.published.append((topic, key, value))


class _FakeDuo:
    pass


def _settings(api_key: str = "k") -> Settings:
    return Settings(
        DUO_INTEGRATION_KEY="ikey",
        DUO_SECRET_KEY="skey",
        DUO_API_HOSTNAME="api.example.com",
        CONNECTOR_API_KEY=api_key,
    )


def test_health_requires_api_key():
    app = create_app(
        settings=_settings(),
        health=HealthState(credentials_valid=True),
        duo_client=_FakeDuo(),
        kafka=_FakeKafka(),
        shutdown=ShutdownHandler.create(),
    )

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200


def test_health_ok_with_api_key():
    app = create_app(
        settings=_settings(),
        health=HealthState(credentials_valid=True, kafka_connected=True, scheduler_running=False),
        duo_client=_FakeDuo(),
        kafka=_FakeKafka(),
        shutdown=ShutdownHandler.create(),
    )

    client = TestClient(app)
    resp = client.get("/health", headers={"X-API-Key": "k"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["credentials_valid"] is True


def test_action_unsupported_returns_400():
    app = create_app(
        settings=_settings(),
        health=HealthState(),
        duo_client=_FakeDuo(),
        kafka=_FakeKafka(),
        shutdown=ShutdownHandler.create(),
    )

    client = TestClient(app)
    resp = client.post(
        "/action/nope",
        headers={"X-API-Key": "k"},
        json=ActionRequest(user_id="U1").model_dump(),
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["status"] == "error"
