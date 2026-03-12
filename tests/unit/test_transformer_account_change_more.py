from __future__ import annotations

from src.transformers.ocsf_account_change import transform_activity_event


def test_transform_activity_event_maps_user_create_and_sets_unmapped():
    raw = {
        "ts": "2026-01-01T00:00:00Z",
        "activity_id": "a1",
        "action": {"name": "user_create"},
        "outcome": {"result": "SUCCESS"},
    }
    out = transform_activity_event(raw)
    assert out is not None
    assert out["activity_id"] == 1
    assert "unmapped" in out


def test_transform_activity_event_returns_none_on_bad_input():
    assert transform_activity_event({}) is None
