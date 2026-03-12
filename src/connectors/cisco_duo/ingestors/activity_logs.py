from __future__ import annotations

import logging
from typing import Any

from src.connectors.cisco_duo.client import DuoClient
from src.core.dedup import LruDeduper
from src.core.state_manager import StateManager, utc_now_ms
from src.kafka.producer import KafkaPublisher
from src.transformers.ocsf_account_change import transform_activity_event
from src.transformers.ocsf_base import epoch_ms_from_iso8601


logger = logging.getLogger(__name__)


JOB_TYPE = "activity_logs"
TOPIC = "ocsf.cisco_duo.account_change"


def run_activity_logs_job(
    *,
    duo_client: DuoClient,
    state_manager: StateManager,
    kafka: KafkaPublisher,
    deduper: LruDeduper | None = None,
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
            "/admin/v2/logs/activity",
            params,
        )

        if isinstance(records, dict):
            if isinstance(records.get("metadata"), dict) and isinstance(metadata, dict) and not metadata:
                metadata = records["metadata"]
            records = records.get("items")

        if records is None:
            logger.warning("Unexpected activity logs response type", extra={"event": "ingest_unexpected", "data": {"type": "missing_items"}})
            break

        if not isinstance(records, list):
            logger.warning("Unexpected activity logs response type", extra={"event": "ingest_unexpected", "data": {"type": str(type(records))}})
            break

        for raw in records:
            if not isinstance(raw, dict):
                continue
            ocsf = transform_activity_event(raw)
            if ocsf is None:
                continue
            key = raw.get("activity_id")
            if deduper is not None and key is not None:
                if deduper.seen(f"activity:{key}"):
                    continue
            kafka.publish(topic=TOPIC, key=str(key) if key else None, value=ocsf)
            try:
                last_processed_ms = epoch_ms_from_iso8601(str(raw["ts"]))
            except Exception:
                pass

        next_offset = metadata.get("next_offset") if isinstance(metadata, dict) else None
        if not next_offset:
            break

    if last_processed_ms is not None:
        state_manager.update_high_water_mark(JOB_TYPE, last_processed_ms)
