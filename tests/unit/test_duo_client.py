from __future__ import annotations

import types

import pytest

from src.connectors.cisco_duo.client import (
    DuoAuthFailureThresholdExceeded,
    DuoClient,
    DuoHttpError,
    DuoNetworkError,
    DuoRateLimitedError,
    DuoServerError,
    DuoUnauthorizedError,
)


class _FakeAdmin:
    def __init__(self):
        self.ikey = "IKEY1234"
        self.calls = []
        self._responses = []

    def queue_response(self, *, response, data):
        self._responses.append((response, data))

    def api_call(self, method, path, params):
        self.calls.append((method, path, dict(params)))
        if not self._responses:
            raise AssertionError("No queued response")
        return self._responses.pop(0)

    def parse_json_response_and_metadata(self, response, data):
        # emulate duo_client.admin.Admin behavior: raise RuntimeError with .status for non-200
        if getattr(response, "status", None) != 200:
            err = RuntimeError("bad")
            err.status = getattr(response, "status", None)
            raise err
        return data, {"next_offset": None}


class _Resp:
    def __init__(self, status: int):
        self.status = status


def test_api_json_call_success_resets_unauthorized_counter():
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(200), data={"ok": True})

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    assert client.api_json_call("GET", "/x", {}) == {"ok": True}
    assert client._consecutive_unauthorized == 0


def test_api_json_call_401_raises_unauthorized_and_counts():
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(401), data={})

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    with pytest.raises(DuoUnauthorizedError):
        client.api_json_call("GET", "/x", {})
    assert client._consecutive_unauthorized == 1


def test_api_json_call_401_threshold_exceeded():
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(401), data={})

    client = DuoClient(_admin=admin, _max_auth_failures=1)
    with pytest.raises(DuoAuthFailureThresholdExceeded):
        client.api_json_call("GET", "/x", {})


def test_api_json_call_429_rate_limited():
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(429), data={})

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    with pytest.raises(DuoRateLimitedError):
        client.api_json_call("GET", "/x", {})


def test_api_json_call_500_retries_then_server_error(monkeypatch):
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(500), data={})
    admin.queue_response(response=_Resp(500), data={})

    slept = {"count": 0}

    def _fake_sleep(_):
        slept["count"] += 1

    monkeypatch.setattr("time.sleep", _fake_sleep)

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    with pytest.raises(DuoServerError):
        client.api_json_call("GET", "/x", {}, max_retries=1, backoff_base_seconds=0.0, backoff_max_seconds=0.0)
    assert slept["count"] >= 1


def test_api_json_call_other_http_status_raises_http_error():
    admin = _FakeAdmin()
    admin.queue_response(response=_Resp(418), data={})

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    with pytest.raises(DuoHttpError) as exc:
        client.api_json_call("GET", "/x", {})
    assert exc.value.status_code == 418


def test_api_json_call_network_error_retries_then_raises(monkeypatch):
    admin = _FakeAdmin()

    def _raise(_method, _path, _params):
        raise OSError("boom")

    admin.api_call = types.MethodType(_raise, admin)

    slept = {"count": 0}

    def _fake_sleep(_):
        slept["count"] += 1

    monkeypatch.setattr("time.sleep", _fake_sleep)

    client = DuoClient(_admin=admin, _max_auth_failures=3)
    with pytest.raises(DuoNetworkError):
        client.api_json_call("GET", "/x", {}, max_retries=1, backoff_base_seconds=0.0, backoff_max_seconds=0.0)
    assert slept["count"] >= 1
