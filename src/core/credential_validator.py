from __future__ import annotations

from dataclasses import dataclass

from src.connectors.cisco_duo.client import (
    DuoAuthFailureThresholdExceeded,
    DuoClient,
    DuoNetworkError,
    DuoUnauthorizedError,
)


class CredentialValidationError(Exception):
    pass


@dataclass
class CredentialValidator:
    duo_client: DuoClient

    def validate_startup_credentials(self) -> None:
        try:
            self.duo_client.api_json_call("GET", "/admin/v1/info/summary", {})
        except DuoUnauthorizedError as exc:
            raise CredentialValidationError("Invalid Duo credentials") from exc
        except DuoNetworkError as exc:
            raise CredentialValidationError("Network error during Duo credential validation") from exc
        except DuoAuthFailureThresholdExceeded as exc:
            raise CredentialValidationError("Duo credentials unauthorized") from exc
