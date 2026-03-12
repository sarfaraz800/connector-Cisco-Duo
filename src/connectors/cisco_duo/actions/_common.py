from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from src.connectors.cisco_duo.client import DuoClient, DuoHttpError, DuoUnauthorizedError
from src.models.ocsf_account_change import OcsfAccountChange
from src.models.requests import ActionRequest
from src.core.state_manager import utc_now_ms
from src.transformers.ocsf_base import build_metadata, compute_type_uid


DIRECTORY_SYNC_CONFLICT_MESSAGE = (
    "User is managed by directory sync and cannot be modified via API"
)


def _resolve_user_id(*, duo_client: DuoClient, request: ActionRequest) -> str:
    if request.user_id:
        return request.user_id

    if request.username:
        users = duo_client.api_json_call(
            "GET",
            "/admin/v1/users",
            {"username": request.username},
        )
        if not isinstance(users, list) or not users:
            raise HTTPException(status_code=404, detail="User not found")
        user = users[0] if isinstance(users[0], dict) else None
        if not user or not user.get("user_id"):
            raise HTTPException(status_code=404, detail="User not found")
        return str(user["user_id"])

    raise HTTPException(
        status_code=400,
        detail="Missing required field: user_id or username",
    )


def _get_user_by_id(*, duo_client: DuoClient, user_id: str) -> dict[str, Any]:
    user = duo_client.api_json_call("GET", f"/admin/v1/users/{user_id}", {})
    if not isinstance(user, dict):
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _get_user_by_username(*, duo_client: DuoClient, username: str) -> dict[str, Any]:
    users = duo_client.api_json_call(
        "GET",
        "/admin/v1/users",
        {"username": username},
    )
    if not isinstance(users, list) or not users:
        raise HTTPException(status_code=404, detail="User not found")
    user = users[0] if isinstance(users[0], dict) else None
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _check_directory_sync(user_obj: dict[str, Any]) -> None:
    if user_obj.get("directory_key"):
        raise HTTPException(status_code=409, detail=DIRECTORY_SYNC_CONFLICT_MESSAGE)


def _build_action_account_change_event(
    *,
    uid: str,
    activity_name: str,
    user_id: str,
    username: str | None,
) -> dict[str, Any]:
    activity_id = 3
    type_uid = compute_type_uid(class_uid=3001, activity_id=activity_id)

    event = OcsfAccountChange(
        activity_id=activity_id,
        activity_name=activity_name,
        type_uid=type_uid,
        type_name="Account Change: Change",
        time=utc_now_ms(),
        status_id=1,
        status="SUCCESS",
        metadata=build_metadata(uid=uid),
        user={"uid": user_id, "name": username or user_id},
    )

    data = event.model_dump(exclude_none=True)
    return data


def _map_duo_errors(exc: Exception) -> None:
    if isinstance(exc, DuoUnauthorizedError):
        raise HTTPException(status_code=401, detail="Unauthorized")

    if isinstance(exc, DuoHttpError):
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail="User not found")
        if exc.status_code == 409:
            raise HTTPException(status_code=409, detail=DIRECTORY_SYNC_CONFLICT_MESSAGE)
        if exc.status_code == 400:
            raise HTTPException(status_code=400, detail="Bad request")

    raise HTTPException(status_code=500, detail="Internal error")
