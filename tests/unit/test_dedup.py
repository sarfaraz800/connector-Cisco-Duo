from src.core.dedup import LruDeduper


def test_lru_deduper_bounded():
    d = LruDeduper(max_size=2)
    assert d.seen("a") is False
    assert d.seen("a") is True
    assert d.seen("b") is False
    assert d.seen("c") is False
    assert d.seen("a") is False
