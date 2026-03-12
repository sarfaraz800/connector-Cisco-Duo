from __future__ import annotations

import logging
from typing import Any

from src.connectors.cisco_duo.client import DuoClient
from src.core.dedup import LruDeduper
from src.core.state_manager import StateManager, utc_now_ms
from src.kafka.producer import KafkaPublisher
from src.transformers.ocsf_account_change import transform_administrator_event


logger = logging.getLogger(__name__)


JOB_TYPE = "administrator_logs"
TOPIC = "ocsf.cisco_duo.account_change"


def run_administrator_logs_job(
    *,
    duo_client: DuoClient,
    state_manager: StateManager,
    kafka: KafkaPublisher,
    deduper: LruDeduper | None = None,
) -> None:
    now_ms = utc_now_ms()
    mintime_ms = state_manager.get_mintime_ms(JOB_TYPE, now_ms=now_ms)

    mintime_seconds = int(mintime_ms / 1000)

    last_processed_ms: int | None = None

    while True:
        params: dict[str, Any] = {"mintime": str(mintime_seconds)}
        records = duo_client.api_json_call("GET", "/admin/v1/logs/administrator", params)

        if not isinstance(records, list):
            logger.warning("Unexpected administrator logs response type", extra={"event": "ingest_unexpected", "data": {"type": str(type(records))}})
            break

        if not records:
            break

        for raw in records:
            if not isinstance(raw, dict):
                continue
            ocsf = transform_administrator_event(raw)
            if ocsf is None:
                continue
            key = f"{raw.get('timestamp')}_{raw.get('action')}_{raw.get('object')}"
            if deduper is not None:
                if deduper.seen(f"admin:{key}"):
                    continue
            kafka.publish(topic=TOPIC, key=key, value=ocsf)
            ts_s = raw.get("timestamp")
            if isinstance(ts_s, (int, float)):
                last_processed_ms = int(float(ts_s) * 1000)

        if len(records) < 1000:
            break

        if last_processed_ms is None:
            break

        mintime_seconds = int(last_processed_ms / 1000) + 1

    if last_processed_ms is not None:
        state_manager.update_high_water_mark(JOB_TYPE, last_processed_ms)
