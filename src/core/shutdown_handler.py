from __future__ import annotations

import logging
import signal
import threading
from dataclasses import dataclass


logger = logging.getLogger(__name__)


@dataclass
class ShutdownHandler:
    _event: threading.Event
    _exit_code: int = 0

    @classmethod
    def create(cls) -> "ShutdownHandler":
        return cls(_event=threading.Event())

    def install_signal_handlers(self) -> None:
        def _handle(signum: int, _frame) -> None:  # type: ignore[no-untyped-def]
            logger.info("Shutdown signal received", extra={"event": "shutdown_signal", "data": {"signal": signum}})
            self.initiate(exit_code=0)

        signal.signal(signal.SIGTERM, _handle)
        signal.signal(signal.SIGINT, _handle)

    def initiate(self, *, exit_code: int) -> None:
        self._exit_code = exit_code
        self._event.set()

    def wait(self) -> None:
        self._event.wait()

    @property
    def exit_code(self) -> int:
        return self._exit_code
