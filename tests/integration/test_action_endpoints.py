from fastapi.testclient import TestClient

from src.api.server import create_app
from src.config import Settings
from src.core.shutdown_handler import ShutdownHandler
from src.health import HealthState


class DummyKafka:
    def __init__(self):
        self.published = []

    def publish(self, *, topic, value, key=None, **kwargs):
        self.published.append((topic, key, value))


class DummyDuoClient:
    def __init__(self):
        self.calls = []

    def api_json_call(self, method, path, params=None, **kwargs):
        self.calls.append((method, path, params))
        if method == "GET" and path == "/admin/v1/users":
            return [{"user_id": "DU1", "directory_key": None}]
        if method == "GET" and path == "/admin/v1/users/DU1":
            return {"user_id": "DU1", "directory_key": None}
        if method == "POST" and path == "/admin/v1/users/DU1":
            return {"user_id": "DU1", "username": "jsmith"}
        raise RuntimeError("Unexpected")


def test_disable_user_success_envelope_and_auth():
    settings = Settings(
        DUO_INTEGRATION_KEY="ikey",
        DUO_SECRET_KEY="skey",
        DUO_API_HOSTNAME="host",
        CONNECTOR_API_KEY="k",
    )
    health = HealthState()
    duo = DummyDuoClient()
    kafka = DummyKafka()
    shutdown = ShutdownHandler.create()

    app = create_app(settings=settings, health=health, duo_client=duo, kafka=kafka, shutdown=shutdown)
    client = TestClient(app)

    r = client.post("/action/disable_user", json={"user_id": "DU1"}, headers={"X-API-Key": "k"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["data"]["status"] == "disabled"

    r2 = client.post("/action/disable_user", json={"user_id": "DU1"})
    assert r2.status_code == 401
