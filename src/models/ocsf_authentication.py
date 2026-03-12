from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OcsfAuthentication(BaseModel):
    model_config = ConfigDict(extra="allow")

    class_uid: int = Field(default=3002)
    class_name: str = Field(default="Authentication")
    category_uid: int = Field(default=3)
    category_name: str = Field(default="Identity & Access Management")

    activity_id: int
    activity_name: str | None = None
    type_uid: int
    type_name: str | None = None

    time: int

    status_id: int | None = None
    status: str | None = None
    status_detail: str | None = None

    severity_id: int | None = None
    severity: str | None = None

    disposition_id: int | None = None
    disposition: str | None = None

    metadata: dict[str, Any]
