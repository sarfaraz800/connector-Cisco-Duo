from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class HealthState:
    credentials_valid: bool = False
    kafka_connected: bool = False
    scheduler_running: bool = False
    last_ingestion: dict[str, str | None] = field(
        default_factory=lambda: {
            "authentication_logs": None,
            "activity_logs": None,
            "administrator_logs": None,
        }
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "credentials_valid": self.credentials_valid,
            "kafka_connected": self.kafka_connected,
            "scheduler_running": self.scheduler_running,
            "last_ingestion": dict(self.last_ingestion),
        }
