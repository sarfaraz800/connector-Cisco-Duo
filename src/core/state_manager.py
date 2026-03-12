from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


logger = logging.getLogger(__name__)


@dataclass
class StateManager:
    state_file_path: str
    lookback_hours: int

    def _default_state(self) -> dict[str, int]:
        return {}

    def load_state(self) -> dict[str, int]:
        path = Path(self.state_file_path)
        if not path.exists():
            return self._default_state()

        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("state is not a dict")
            normalized: dict[str, int] = {}
            for k, v in data.items():
                if isinstance(k, str) and isinstance(v, int):
                    normalized[k] = v
            return normalized
        except Exception as exc:
            logger.warning("State file unreadable or corrupted; falling back to lookback window", extra={"event": "state_corrupt", "data": {"path": self.state_file_path}})
            return self._default_state()

    def persist_state(self, state: dict[str, int]) -> None:
        path = Path(self.state_file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=str(path.parent),
            delete=False,
            suffix=str(path.suffix) + ".tmp",
            encoding="utf-8",
        ) as f:
            f.write(json.dumps(state, separators=(",", ":")))
            tmp_path = f.name
        os.replace(tmp_path, str(path))

    def get_mintime_ms(self, job_type: str, *, now_ms: int) -> int:
        state = self.load_state()
        last = state.get(job_type)
        if last is None:
            lookback_ms = self.lookback_hours * 60 * 60 * 1000
            return max(0, now_ms - lookback_ms)
        return last + 1

    def update_high_water_mark(self, job_type: str, last_processed_ts_ms: int) -> None:
        state = self.load_state()
        state[job_type] = int(last_processed_ts_ms)
        self.persist_state(state)


def utc_now_ms() -> int:
    return int(datetime.now(tz=timezone.utc).timestamp() * 1000)
