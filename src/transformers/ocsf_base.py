from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any


def epoch_ms_from_iso8601(value: str) -> int:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return int(dt.timestamp() * 1000)


def epoch_ms_from_seconds(value: int | float) -> int:
    return int(float(value) * 1000)


def build_metadata(*, uid: str | None = None) -> dict[str, Any]:
    return {
        "uid": uid or str(uuid.uuid4()),
        "product": {"vendor_name": "Cisco", "name": "Duo Security"},
        "version": "1.7.0",
    }


def compute_type_uid(*, class_uid: int, activity_id: int) -> int:
    return class_uid * 100 + activity_id
