import json

from src.core.state_manager import StateManager


def test_state_manager_fallback_on_corrupt_file(tmp_path):
    state_path = tmp_path / "state.json"
    state_path.write_text("not-json", encoding="utf-8")

    sm = StateManager(state_file_path=str(state_path), lookback_hours=24)
    state = sm.load_state()
    assert state == {}


def test_state_manager_persist_and_load(tmp_path):
    state_path = tmp_path / "state.json"
    sm = StateManager(state_file_path=str(state_path), lookback_hours=24)

    sm.update_high_water_mark("authentication_logs", 123)
    loaded = sm.load_state()
    assert loaded["authentication_logs"] == 123

    raw = json.loads(state_path.read_text(encoding="utf-8"))
    assert raw["authentication_logs"] == 123
