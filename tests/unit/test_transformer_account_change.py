from src.transformers.ocsf_account_change import transform_activity_event, transform_administrator_event


def test_transform_activity_maps_known_actions():
    raw = {
        "ts": "2026-03-10T10:00:00+00:00",
        "activity_id": "123",
        "action": {"name": "user_update"},
        "outcome": {"result": "SUCCESS"},
    }
    out = transform_activity_event(raw)
    assert out is not None
    assert out["class_uid"] == 3001
    assert out["activity_id"] == 3
    assert out["type_uid"] == 300103
    assert out["status_id"] == 1


def test_transform_activity_unknown_action_maps_99():
    raw = {
        "ts": "2026-03-10T10:00:00+00:00",
        "activity_id": "123",
        "action": {"name": "something_else"},
        "outcome": {"result": "FAILURE"},
    }
    out = transform_activity_event(raw)
    assert out is not None
    assert out["activity_id"] == 99


def test_transform_admin_timestamp_seconds_scaled():
    raw = {"timestamp": 1700000000, "action": "a", "object": "o"}
    out = transform_administrator_event(raw)
    assert out is not None
    assert out["time"] == 1700000000 * 1000
