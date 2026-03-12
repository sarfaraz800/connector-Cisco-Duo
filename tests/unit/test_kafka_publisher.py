from __future__ import annotations

import types

import pytest

from src.kafka.producer import KafkaProducerConfig, KafkaPublishError, KafkaPublisher


class _Future:
    def __init__(self, exc: Exception | None = None):
        self._exc = exc

    def get(self, timeout=None):
        if self._exc:
            raise self._exc
        return None


class _Producer:
    def __init__(self):
        self.sent = []
        self.flushed = False
        self.closed = False
        self._fail = False

    def send(self, topic, key=None, value=None):
        self.sent.append((topic, key, value))
        if self._fail:
            return _Future(RuntimeError("send failed"))
        return _Future()

    def flush(self, timeout=None):
        self.flushed = True

    def close(self, timeout=None):
        self.closed = True


def test_publish_success(monkeypatch):
    producer = _Producer()

    def _fake_kafka_producer(*args, **kwargs):
        return producer

    # patch where it's imported inside __init__
    monkeypatch.setitem(__import__("builtins").__dict__, "__KAFKA_PRODUCER__", _fake_kafka_producer)

    import src.kafka.producer as mod

    def _init_patch(self, config):
        self._KafkaError = Exception
        self._producer = producer

    monkeypatch.setattr(mod.KafkaPublisher, "__init__", _init_patch)

    pub = KafkaPublisher(KafkaProducerConfig(bootstrap_servers="x"))
    pub.publish(topic="t", key="k", value={"a": 1}, max_retries=1)
    assert producer.sent


def test_publish_retries_and_raises(monkeypatch):
    producer = _Producer()
    producer._fail = True

    import src.kafka.producer as mod

    def _init_patch(self, config):
        self._KafkaError = Exception
        self._producer = producer

    monkeypatch.setattr(mod.KafkaPublisher, "__init__", _init_patch)

    slept = {"count": 0}

    def _fake_sleep(_):
        slept["count"] += 1

    monkeypatch.setattr(mod.time, "sleep", _fake_sleep)

    pub = KafkaPublisher(KafkaProducerConfig(bootstrap_servers="x"))
    with pytest.raises(KafkaPublishError):
        pub.publish(topic="t", key="k", value={"a": 1}, max_retries=1, backoff_base_seconds=0.0, backoff_max_seconds=0.0)
    assert slept["count"] >= 1


def test_flush_and_close_no_throw(monkeypatch):
    producer = _Producer()

    import src.kafka.producer as mod

    def _init_patch(self, config):
        self._KafkaError = Exception
        self._producer = producer

    monkeypatch.setattr(mod.KafkaPublisher, "__init__", _init_patch)

    pub = KafkaPublisher(KafkaProducerConfig(bootstrap_servers="x"))
    pub.flush()
    pub.close()
    assert producer.flushed is True
    assert producer.closed is True
