from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any


logger = logging.getLogger(__name__)


@dataclass
class KafkaProducerConfig:
    bootstrap_servers: str


class KafkaPublishError(Exception):
    pass


class KafkaPublisher:
    def __init__(self, config: KafkaProducerConfig):
        from kafka import KafkaProducer

        self._KafkaError = None
        try:
            from kafka.errors import KafkaError  # type: ignore

            self._KafkaError = KafkaError
        except Exception:
            self._KafkaError = Exception

        self._producer = KafkaProducer(
            bootstrap_servers=config.bootstrap_servers,
            acks="all",
            key_serializer=lambda v: v.encode("utf-8") if isinstance(v, str) else v,
            value_serializer=lambda v: json.dumps(v, separators=(",", ":")).encode("utf-8"),
        )

    def publish(
        self,
        *,
        topic: str,
        value: dict[str, Any],
        key: str | None = None,
        max_retries: int = 5,
        backoff_base_seconds: float = 1.0,
        backoff_max_seconds: float = 60.0,
    ) -> None:
        attempt = 0
        while True:
            try:
                future = self._producer.send(topic, key=key, value=value)
                future.get(timeout=30)
                return
            except Exception as exc:
                attempt += 1
                if attempt > max_retries:
                    logger.error(
                        "Kafka publish failed after retries",
                        extra={"event": "kafka_publish_failed", "data": {"topic": topic, "key": key, "value": value}},
                    )
                    raise KafkaPublishError(str(exc)) from exc

                sleep_for = min(backoff_max_seconds, backoff_base_seconds * (2 ** (attempt - 1)))
                time.sleep(sleep_for)

    def flush(self, timeout_seconds: float = 10.0) -> None:
        try:
            self._producer.flush(timeout=timeout_seconds)
        except Exception:
            logger.warning("Kafka flush failed", extra={"event": "kafka_flush_failed"})

    def close(self) -> None:
        try:
            self._producer.close(timeout=10)
        except Exception:
            logger.warning("Kafka close failed", extra={"event": "kafka_close_failed"})
