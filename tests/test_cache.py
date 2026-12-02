from __future__ import annotations

import os

from conftest import write_transcript

from pi_sessions.core.cache import TokenCache
from pi_sessions.core.parser import compute_token_stats, get_token_stats


def test_cache_roundtrip_and_invalidation(tmp_path):
    f = tmp_path / "s.jsonl"
    write_transcript(f, exchanges=2)
    cache_path = tmp_path / "cache.json"

    cache = TokenCache(cache_path)
    first = get_token_stats(f, cache)
    assert first.total == 30
    cache.save()
    assert cache_path.is_file()

    # a fresh cache instance serves the stored entry
    cache2 = TokenCache(cache_path)
    cached = cache2.get(f)
    assert cached is not None
    assert cached.total == 30

    # modifying the file invalidates the entry
    write_transcript(f, exchanges=3)
    os.utime(f, ns=(1, 1))  # force a different mtime
    assert cache2.get(f) is None
    assert get_token_stats(f, cache2).total == 45


def test_corrupted_cache_file_is_tolerated(tmp_path):
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("{not json", encoding="utf-8")
    cache = TokenCache(cache_path)
    f = tmp_path / "s.jsonl"
    write_transcript(f)
    assert get_token_stats(f, cache).total == 30


def test_growing_file_is_read_incrementally(tmp_path):
    f = tmp_path / "s.jsonl"
    write_transcript(f, exchanges=3)
    lines = f.read_bytes().splitlines(keepends=True)
    cache = TokenCache(tmp_path / "cache.json")

    # a live session: the last entry is only half written at the first scan
    f.write_bytes(b"".join(lines[:5]) + lines[5][:10])
    assert get_token_stats(f, cache).total == 30
    assert cache.get_partial(f)[1] == len(b"".join(lines[:5]))  # resumes before the cut line
    # a second branch off u0, appended later, must be counted from the cached leaves
    f.write_bytes(b"".join(lines) + lines[2].replace(b'"a0"', b'"a9"', 1))
    os.utime(f, ns=(1, 1))
    incremental = get_token_stats(f, cache)
    assert incremental == compute_token_stats(f)
    assert incremental.total == 60 and incremental.messages == 7 and incremental.branches == 2


def test_prune_survives_a_put_from_another_scan(tmp_path):
    # a superseded scan's thread may put() while the newer one prunes
    cache = TokenCache(tmp_path / "c.json")
    f = tmp_path / "s.jsonl"
    write_transcript(f)
    stats, stat = compute_token_stats(f), f.stat()
    cache.put(tmp_path / "gone.jsonl", stats, stat, stat.st_size, set())

    class PutWhileChecked(set):
        def __contains__(self, key):
            cache.put(tmp_path / "late.jsonl", stats, stat, stat.st_size, set())
            return super().__contains__(key)

    cache.prune(PutWhileChecked())
    assert cache.get_partial(tmp_path / "gone.jsonl") is None
    assert cache.get_partial(tmp_path / "late.jsonl") is not None
