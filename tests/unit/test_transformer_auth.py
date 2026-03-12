from src.transformers.ocsf_authentication import transform_authentication_event


def test_transform_auth_success_maps_status_and_ids():
    raw = {
        "result": "success",
        "event_type": "authentication",
        "isotimestamp": "2026-03-10T10:00:00+00:00",
        "txid": "abc",
    }
    out = transform_authentication_event(raw)
    assert out is not None
    assert out["class_uid"] == 3002
    assert out["activity_id"] == 1
    assert out["type_uid"] == 300201
    assert out["status_id"] == 1
    assert out["disposition_id"] == 1
    assert out["severity_id"] == 1
    assert out["metadata"]["uid"] == "abc"


def test_transform_auth_missing_timestamp_returns_none():
    raw = {"result": "success", "event_type": "authentication"}
    out = transform_authentication_event(raw)
    assert out is None
