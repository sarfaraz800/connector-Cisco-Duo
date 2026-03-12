from __future__ import annotations

import logging
from typing import Any

from src.models.ocsf_account_change import OcsfAccountChange
from src.transformers.ocsf_base import build_metadata, compute_type_uid, epoch_ms_from_iso8601, epoch_ms_from_seconds


logger = logging.getLogger(__name__)


def _map_activity_action_to_activity_id(action_name: str) -> int:
    name = (action_name or "").lower()
    if name == "user_create":
        return 1
    if name == "user_update":
        return 3
    if name == "user_delete":
        return 4

    # TODO: Status change mappings (disabled->5, active->6) require exact Duo action.name strings.
    return 99


def transform_activity_event(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        action = raw.get("action")
        action_name = action.get("name") if isinstance(action, dict) else None
        activity_id = _map_activity_action_to_activity_id(str(action_name or ""))
        type_uid = compute_type_uid(class_uid=3001, activity_id=activity_id)

        time_ms = epoch_ms_from_iso8601(str(raw["ts"]))

        uid = raw.get("activity_id")
        outcome = raw.get("outcome")
        outcome_result = outcome.get("result") if isinstance(outcome, dict) else None
        event = OcsfAccountChange(
            activity_id=activity_id,
            type_uid=type_uid,
            time=time_ms,
            status_id=1 if str(outcome_result or "").upper() == "SUCCESS" else 2,
            status=outcome_result,
            metadata=build_metadata(uid=str(uid) if uid is not None else None),
        )

        as_dict = event.model_dump(exclude_none=True)
        as_dict["unmapped"] = dict(raw)
        return as_dict
    except Exception:
        logger.exception("Activity event transformation failed", extra={"event": "transform_error", "data": {"raw": raw}})
        return None


def transform_administrator_event(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        activity_id = 99
        type_uid = compute_type_uid(class_uid=3001, activity_id=activity_id)

        time_ms = epoch_ms_from_seconds(raw["timestamp"])

        uid = f"{raw.get('timestamp')}_{raw.get('action')}_{raw.get('object')}"

        event = OcsfAccountChange(
            activity_id=activity_id,
            type_uid=type_uid,
            time=time_ms,
            metadata=build_metadata(uid=uid),
        )

        as_dict = event.model_dump(exclude_none=True)
        as_dict["unmapped"] = dict(raw)
        return as_dict
    except Exception:
        logger.exception("Administrator event transformation failed", extra={"event": "transform_error", "data": {"raw": raw}})
        return None
