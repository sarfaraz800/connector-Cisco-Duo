from __future__ import annotations

import logging
from typing import Any

from src.models.ocsf_authentication import OcsfAuthentication
from src.transformers.ocsf_base import build_metadata, compute_type_uid, epoch_ms_from_iso8601


logger = logging.getLogger(__name__)


_STATUS_ID = {
    "success": 1,
    "denied": 2,
    "failure": 2,
    "fraud": 2,
    "error": 99,
}

_SEVERITY_ID = {
    "success": 1,
    "denied": 2,
    "fraud": 4,
    "error": 3,
}

_DISPOSITION_ID = {
    "success": 1,
    "denied": 2,
    "fraud": 2,
    "error": 0,
}

_ACTIVITY_ID = {
    "authentication": 1,
    "enrollment": 99,
}


def transform_authentication_event(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        result = str(raw.get("result") or "").lower()
        event_type = str(raw.get("event_type") or "").lower()

        activity_id = _ACTIVITY_ID.get(event_type, 99)
        type_uid = compute_type_uid(class_uid=3002, activity_id=activity_id)

        time_ms = epoch_ms_from_iso8601(str(raw["isotimestamp"]))

        event = OcsfAuthentication(
            activity_id=activity_id,
            type_uid=type_uid,
            time=time_ms,
            status_id=_STATUS_ID.get(result),
            status=result or None,
            status_detail=raw.get("reason"),
            severity_id=_SEVERITY_ID.get(result),
            disposition_id=_DISPOSITION_ID.get(result),
            metadata=build_metadata(uid=str(raw.get("txid") or None)),
        )

        as_dict = event.model_dump(exclude_none=True)
        as_dict["unmapped"] = dict(raw)
        return as_dict
    except Exception:
        logger.exception("Authentication event transformation failed", extra={"event": "transform_error", "data": {"raw": raw}})
        return None
