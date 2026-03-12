from __future__ import annotations

import pytest
from fastapi import HTTPException

from src.connectors import actions as actions_module
from src.connectors.cisco_duo.actions import _common
from src.connectors.cisco_duo.actions.disable_user import disable_user
from src.connectors.cisco_duo.actions.enable_user import enable_user
from src.connectors.cisco_duo.client import DuoHttpError, DuoUnauthorizedError
from src.models.requests import ActionRequest


class _FakeKafka:
    def __init__(self):
        self.published = []

    def publish(self, *, topic, key, value):
        self.published.append((topic, key, value))


class _FakeDuo:
    def __init__(self):
        self.calls = []
        self.responses = {}

    def set_response(self, method, path, value):
        self.responses[(method, path)] = value

    def api_json_call(self, method, path, params):
        self.calls.append((method, path, dict(params)))
        v = self.responses.get((method, path))
        if isinstance(v, Exception):
            raise v
        return v


def test_disable_user_happy_path_by_user_id():
    duo = _FakeDuo()
    kafka = _FakeKafka()

    duo.set_response("GET", "/admin/v1/users/U1", {"user_id": "U1"})
    duo.set_response("POST", "/admin/v1/users/U1", {"user_id": "U1", "username": "alice"})

    resp = disable_user(duo_client=duo, kafka=kafka, request=ActionRequest(user_id="U1"))
    assert resp["status"] == "success"
    assert resp["data"]["status"] == "disabled"
    assert kafka.published


def test_enable_user_happy_path_by_username_resolves_user():
    duo = _FakeDuo()
    kafka = _FakeKafka()

    duo.set_response("GET", "/admin/v1/users", [{"user_id": "U2", "username": "bob"}])
    duo.set_response("POST", "/admin/v1/users/U2", {"user_id": "U2", "username": "bob"})

    resp = enable_user(duo_client=duo, kafka=kafka, request=ActionRequest(username="bob"))
    assert resp["status"] == "success"
    assert resp["data"]["status"] == "active"


def test_action_directory_sync_conflict():
    duo = _FakeDuo()
    kafka = _FakeKafka()

    duo.set_response("GET", "/admin/v1/users/U3", {"user_id": "U3", "directory_key": "dk"})

    with pytest.raises(HTTPException) as exc:
        disable_user(duo_client=duo, kafka=kafka, request=ActionRequest(user_id="U3"))
    assert exc.value.status_code == 409


def test_action_maps_duo_http_error_404_to_not_found():
    duo = _FakeDuo()
    kafka = _FakeKafka()

    duo.set_response("GET", "/admin/v1/users/U4", DuoHttpError(404, "no"))

    with pytest.raises(HTTPException) as exc:
        enable_user(duo_client=duo, kafka=kafka, request=ActionRequest(user_id="U4"))
    assert exc.value.status_code == 404


def test_action_maps_duo_unauthorized_to_401():
    duo = _FakeDuo()
    kafka = _FakeKafka()

    duo.set_response("GET", "/admin/v1/users/U5", DuoUnauthorizedError("no"))

    with pytest.raises(HTTPException) as exc:
        disable_user(duo_client=duo, kafka=kafka, request=ActionRequest(user_id="U5"))
    assert exc.value.status_code == 401


def test_connectors_actions_module_exports_are_callable():
    assert callable(actions_module.enable_user)
    assert callable(actions_module.disable_user)


def test_common_resolve_user_id_missing_fields_400():
    duo = _FakeDuo()
    with pytest.raises(HTTPException) as exc:
        _common._resolve_user_id(duo_client=duo, request=ActionRequest())
    assert exc.value.status_code == 400


def test_common_resolve_user_id_username_not_found_404():
    duo = _FakeDuo()
    duo.set_response("GET", "/admin/v1/users", [])
    with pytest.raises(HTTPException) as exc:
        _common._resolve_user_id(duo_client=duo, request=ActionRequest(username="nobody"))
    assert exc.value.status_code == 404


def test_common_get_user_by_id_non_dict_404():
    duo = _FakeDuo()
    duo.set_response("GET", "/admin/v1/users/U9", [])
    with pytest.raises(HTTPException) as exc:
        _common._get_user_by_id(duo_client=duo, user_id="U9")
    assert exc.value.status_code == 404


def test_common_check_directory_sync_ok_when_not_managed():
    _common._check_directory_sync({"user_id": "U1"})


def test_common_build_action_event_contains_expected_fields():
    event = _common._build_action_account_change_event(
        uid="x",
        activity_name="Disable User",
        user_id="U1",
        username="alice",
    )
    assert event["activity_name"] == "Disable User"
    assert event["user"]["uid"] == "U1"


@pytest.mark.parametrize(
    "exc,expected",
    [
        (DuoHttpError(400, "bad"), 400),
        (DuoHttpError(409, "conflict"), 409),
        (DuoHttpError(404, "missing"), 404),
        (DuoHttpError(500, "nope"), 500),
    ],
)
def test_common_map_duo_errors_http_statuses(exc, expected):
    with pytest.raises(HTTPException) as e:
        _common._map_duo_errors(exc)
    assert e.value.status_code == expected
