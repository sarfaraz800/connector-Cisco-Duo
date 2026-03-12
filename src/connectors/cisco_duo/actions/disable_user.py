from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from src.connectors.cisco_duo.actions._common import (
    _build_action_account_change_event,
    _check_directory_sync,
    _get_user_by_id,
    _get_user_by_username,
    _map_duo_errors,
    _resolve_user_id,
)
from src.connectors.cisco_duo.client import DuoClient
from src.kafka.producer import KafkaPublisher
from src.models.requests import ActionRequest


TOPIC = "ocsf.cisco_duo.account_change"


def disable_user(*, duo_client: DuoClient, kafka: KafkaPublisher, request: ActionRequest) -> dict[str, Any]:
    try:
        user_id = _resolve_user_id(duo_client=duo_client, request=request)

        if request.username:
            user_pre = _get_user_by_username(duo_client=duo_client, username=request.username)
        else:
            user_pre = _get_user_by_id(duo_client=duo_client, user_id=user_id)

        _check_directory_sync(user_pre)

        user_obj = duo_client.api_json_call("POST", f"/admin/v1/users/{user_id}", {"status": "disabled"})
        if not isinstance(user_obj, dict):
            raise HTTPException(status_code=500, detail="Unexpected Duo response")

        username = user_obj.get("username") or user_obj.get("name")

        event = _build_action_account_change_event(
            uid=f"disable_user:{user_id}",
            activity_name="Disable User",
            user_id=str(user_id),
            username=str(username) if username else None,
        )
        kafka.publish(topic=TOPIC, key=str(user_id), value=event)

        return {
            "status": "success",
            "message": "User disabled successfully",
            "data": {
                "user_id": str(user_id),
                "username": str(username) if username else None,
                "status": "disabled",
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        _map_duo_errors(exc)
        raise
