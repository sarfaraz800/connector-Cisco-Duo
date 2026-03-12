from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ActionRequest(BaseModel):
    user_id: str | None = Field(default=None)
    username: str | None = Field(default=None)


class ActionResponse(BaseModel):
    status: str
    message: str
    data: dict[str, Any] | None = None
