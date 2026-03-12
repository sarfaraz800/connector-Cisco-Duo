from __future__ import annotations

import logging

import pytest

from src.config import mask_integration_key
from src.core.credential_validator import CredentialValidationError, CredentialValidator
from src.core.shutdown_handler import ShutdownHandler
from src.health import HealthState
from src.logging_config import _redact, configure_logging
from src.connectors.cisco_duo.client import DuoAuthFailureThresholdExceeded, DuoNetworkError, DuoUnauthorizedError


class _FakeDuo:
    def __init__(self, exc: Exception | None = None):
        self.exc = exc
        self.calls = []

    def api_json_call(self, method, path, params):
        self.calls.append((method, path, dict(params)))
        if self.exc:
            raise self.exc
        return {"ok": True}


def test_mask_integration_key():
    assert mask_integration_key("abcd1234") == "abcd***"
    assert mask_integration_key("") == ""


def test_health_state_to_dict_copies_last_ingestion():
    hs = HealthState(credentials_valid=True)
    d = hs.to_dict()
    assert d["credentials_valid"] is True
    assert isinstance(d["last_ingestion"], dict)


def test_shutdown_handler_initiate_and_exit_code():
    sh = ShutdownHandler.create()
    sh.initiate(exit_code=2)
    assert sh.exit_code == 2


def test_credential_validator_success():
    duo = _FakeDuo()
    CredentialValidator(duo_client=duo).validate_startup_credentials()
    assert duo.calls


@pytest.mark.parametrize(
    "exc,msg",
    [
        (DuoUnauthorizedError("x"), "Invalid Duo credentials"),
        (DuoNetworkError("x"), "Network error during Duo credential validation"),
        (DuoAuthFailureThresholdExceeded("x"), "Duo credentials unauthorized"),
    ],
)
def test_credential_validator_maps_errors(exc, msg):
    duo = _FakeDuo(exc=exc)
    with pytest.raises(CredentialValidationError) as e:
        CredentialValidator(duo_client=duo).validate_startup_credentials()
    assert msg in str(e.value)


def test_redact_and_configure_logging():
    redacted = _redact({"password": "x", "nested": {"token": "y"}, "ok": 1})
    assert redacted["password"] == "***"
    assert redacted["nested"]["token"] == "***"

    configure_logging("INFO")
    root = logging.getLogger()
    assert root.handlers
