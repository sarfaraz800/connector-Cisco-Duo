from __future__ import annotations

from collections import OrderedDict


class LruDeduper:
    def __init__(self, *, max_size: int = 10_000):
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._max_size = max_size
        self._store: OrderedDict[str, None] = OrderedDict()

    def seen(self, key: str) -> bool:
        if key in self._store:
            self._store.move_to_end(key)
            return True
        self._store[key] = None
        self._store.move_to_end(key)
        if len(self._store) > self._max_size:
            self._store.popitem(last=False)
        return False
