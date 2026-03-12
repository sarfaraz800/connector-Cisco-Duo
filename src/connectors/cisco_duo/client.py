from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from duo_client.admin import Admin

from src.config import Settings, mask_integration_key


class DuoClientError(Exception):
    pass


class DuoUnauthorizedError(DuoClientError):
    pass


class DuoRateLimitedError(DuoClientError):
    pass


class DuoServerError(DuoClientError):
    pass


class DuoNetworkError(DuoClientError):
    pass


class DuoHttpError(DuoClientError):
    def __init__(self, status_code: int | None, message: str):
        super().__init__(message)
        self.status_code = status_code


class DuoAuthFailureThresholdExceeded(DuoClientError):
    pass


@dataclass
class DuoClient:
    _admin: Admin
    _max_auth_failures: int
    _consecutive_unauthorized: int = 0

    @classmethod
    def from_settings(cls, settings: Settings, *, timeout_seconds: float = 30.0) -> "DuoClient":
        admin = Admin(
            settings.duo_integration_key,
            settings.duo_secret_key,
            settings.duo_api_hostname,
            timeout=timeout_seconds,
        )
        return cls(_admin=admin, _max_auth_failures=settings.max_auth_failures)

    def _record_unauthorized_and_maybe_raise(self) -> None:
        self._consecutive_unauthorized += 1
        if self._consecutive_unauthorized >= self._max_auth_failures:
            raise DuoAuthFailureThresholdExceeded(
                f"Exceeded max consecutive 401s ({self._max_auth_failures})"
            )

    def _reset_unauthorized_counter(self) -> None:
        self._consecutive_unauthorized = 0

    def api_json_call(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        max_retries: int = 3,
        backoff_base_seconds: float = 2.0,
        backoff_max_seconds: float = 60.0,
    ) -> Any:
        result, _metadata = self.api_json_call_with_metadata(
            method,
            path,
            params,
            max_retries=max_retries,
            backoff_base_seconds=backoff_base_seconds,
            backoff_max_seconds=backoff_max_seconds,
        )
        return result

    def api_json_call_with_metadata(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        max_retries: int = 3,
        backoff_base_seconds: float = 2.0,
        backoff_max_seconds: float = 60.0,
    ) -> tuple[Any, dict[str, Any]]:
        if params is None:
            params = {}

        attempt = 0
        while True:
            try:
                response, data = self._admin.api_call(method, path, params)
                result, metadata = self._admin.parse_json_response_and_metadata(response, data)
                self._reset_unauthorized_counter()
                return result, metadata
            except RuntimeError as exc:
                status = getattr(exc, "status", None)
                message = str(exc)

                if status == 401:
                    self._record_unauthorized_and_maybe_raise()
                    raise DuoUnauthorizedError(
                        f"Unauthorized from Duo API (ikey={mask_integration_key(self._admin.ikey)})"
                    ) from exc

                if status == 429:
                    raise DuoRateLimitedError("Rate limited by Duo API") from exc

                if status in (500, 502, 503, 504):
                    attempt += 1
                    if attempt > max_retries:
                        raise DuoServerError(f"Duo API server error after retries: {message}") from exc
                    sleep_for = min(backoff_max_seconds, backoff_base_seconds * (2 ** (attempt - 1)))
                    time.sleep(sleep_for)
                    continue

                raise DuoHttpError(status, message) from exc
            except Exception as exc:  # network/ssl/socket errors from underlying libs
                attempt += 1
                if attempt > max_retries:
                    raise DuoNetworkError(f"Network error calling Duo API: {exc}") from exc
                sleep_for = min(backoff_max_seconds, backoff_base_seconds * (2 ** (attempt - 1)))
                time.sleep(sleep_for)
                continue
