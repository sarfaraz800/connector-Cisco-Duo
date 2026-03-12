from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


_REDACT_KEYS = {
    "password",
    "secret",
    "secret_key",
    "skey",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "authorization",
    "DUO_SECRET_KEY",
}


def _redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        redacted: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k) in _REDACT_KEYS:
                redacted[k] = "***"
            else:
                redacted[k] = _redact(v)
        return redacted
    if isinstance(obj, list):
        return [_redact(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_redact(v) for v in obj)
    return obj


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, dict):
            record.args = _redact(record.args)
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)

        for key in ("event", "data"):
            if hasattr(record, key):
                payload[key] = _redact(getattr(record, key))

        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str) -> None:
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.INFO))

    root = logging.getLogger()
    for handler in root.handlers:
        handler.setFormatter(JsonFormatter())
        handler.addFilter(RedactionFilter())
