from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from src.config import Settings
from src.models.requests import ActionRequest
from src.connectors.cisco_duo.actions.disable_user import disable_user
from src.connectors.cisco_duo.actions.enable_user import enable_user
from src.connectors.cisco_duo.client import DuoAuthFailureThresholdExceeded


router = APIRouter()


def _require_api_key(settings: Settings, x_api_key: str | None) -> None:
    if not x_api_key or x_api_key != settings.connector_api_key:
        raise HTTPException(status_code=401, detail="Unauthorized")


def api_key_auth(request: Request, x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    settings: Settings = request.app.state.settings
    _require_api_key(settings, x_api_key)


@router.get("/health")
def health(request: Request):
    health_state = request.app.state.health
    return {
        "status": "healthy",
        **health_state.to_dict(),
    }


@router.post("/action/{actionName}", dependencies=[Depends(api_key_auth)])
def action(request: Request, actionName: str, body: ActionRequest):
    duo_client = request.app.state.duo_client
    kafka = request.app.state.kafka
    shutdown = request.app.state.shutdown

    try:
        if actionName == "disable_user":
            payload = disable_user(duo_client=duo_client, kafka=kafka, request=body)
            return JSONResponse(status_code=200, content=payload)
        if actionName == "enable_user":
            payload = enable_user(duo_client=duo_client, kafka=kafka, request=body)
            return JSONResponse(status_code=200, content=payload)

        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": f"Unsupported action: {actionName}. Supported actions: enable_user, disable_user",
                "data": None,
            },
        )
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "message": str(exc.detail), "data": None},
        )
    except DuoAuthFailureThresholdExceeded:
        shutdown.initiate(exit_code=1)
        return JSONResponse(
            status_code=401,
            content={"status": "error", "message": "Unauthorized", "data": None},
        )
