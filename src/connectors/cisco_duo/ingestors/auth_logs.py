from __future__ import annotations

import logging
from typing import Any

from src.connectors.cisco_duo.client import DuoClient
from src.core.state_manager import StateManager, utc_now_ms
from src.kafka.producer import KafkaPublisher
from src.transformers.ocsf_authentication import transform_authentication_event
from src.transformers.ocsf_base import epoch_ms_from_iso8601


logger = logging.getLogger(__name__)


JOB_TYPE = "authentication_logs"
TOPIC = "ocsf.cisco_duo.authentication"


def run_authentication_logs_job(
    *,
    duo_client: DuoClient,
    state_manager: StateManager,
    kafka: KafkaPublisher,
) -> None:
    now_ms = utc_now_ms()
    mintime_ms = state_manager.get_mintime_ms(JOB_TYPE, now_ms=now_ms)
    maxtime_ms = now_ms - 120_000

    next_offset: str | None = None
    last_processed_ms: int | None = None

    while True:
        params: dict[str, Any] = {
            "mintime": str(mintime_ms),
            "maxtime": str(maxtime_ms),
            "limit": str(1000),
            "sort": "ts:asc",
        }
        if next_offset:
            params["next_offset"] = next_offset

        records, metadata = duo_client.api_json_call_with_metadata(
            "GET",
            "/admin/v2/logs/authentication",
            params,
        )

        if isinstance(records, dict):
            if isinstance(records.get("metadata"), dict) and isinstance(metadata, dict) and not metadata:
                metadata = records["metadata"]
            records = records.get("authlogs")

        if records is None:
            logger.warning("Unexpected auth logs response type", extra={"event": "ingest_unexpected", "data": {"type": "missing_authlogs"}})
            break

        if not isinstance(records, list):
            logger.warning("Unexpected auth logs response type", extra={"event": "ingest_unexpected", "data": {"type": str(type(records))}})
            break

        for raw in records:
            if not isinstance(raw, dict):
                continue
            ocsf = transform_authentication_event(raw)
            if ocsf is None:
                continue
            key = raw.get("txid")
            kafka.publish(topic=TOPIC, key=str(key) if key else None, value=ocsf)
            try:
                last_processed_ms = epoch_ms_from_iso8601(str(raw["isotimestamp"]))
            except Exception:
                pass

        next_offset = metadata.get("next_offset") if isinstance(metadata, dict) else None
        if not next_offset:
            break

    if last_processed_ms is not None:
        state_manager.update_high_water_mark(JOB_TYPE, last_processed_ms)
