"""Tests for the production authentication rate limiter."""
import pytest

from worldcore.auth.rate_limit import AuthRateLimiter


def test_rate_limiter_enforces_sliding_window():
    limiter = AuthRateLimiter(limit=2, window_seconds=10)
    assert limiter.allow("client-a", now=100)
    assert limiter.allow("client-a", now=105)
    assert not limiter.allow("client-a", now=109)
    assert limiter.allow("client-a", now=110)


def test_rate_limiter_bounds_number_of_tracked_client_keys():
    limiter = AuthRateLimiter(limit=2, window_seconds=10, max_keys=2)
    assert limiter.allow("client-a", now=100)
    assert limiter.allow("client-b", now=100)
    assert not limiter.allow("client-c", now=101)
    assert limiter.allow("client-c", now=111)


def test_rate_limiter_rejects_empty_client_key():
    limiter = AuthRateLimiter()
    assert not limiter.allow("", now=1)
    assert not limiter.allow("   ", now=1)


@pytest.mark.parametrize("kwargs", [
    {"limit": 0},
    {"window_seconds": 0},
    {"max_keys": 0},
])
def test_rate_limiter_rejects_non_positive_limits(kwargs):
    with pytest.raises(ValueError):
        AuthRateLimiter(**kwargs)



def test_sqlite_rate_limiter_is_shared_between_instances(tmp_path):
    from worldcore.auth.rate_limit import SQLiteAuthRateLimiter

    path = str(tmp_path / "shared-auth.sqlite3")
    first = SQLiteAuthRateLimiter(path, limit=2, window_seconds=10)
    second = SQLiteAuthRateLimiter(path, limit=2, window_seconds=10)
    assert first.allow("ip:client-a", now=100)
    assert second.allow("ip:client-a", now=105)
    assert not first.allow("ip:client-a", now=109)
    assert second.allow("ip:client-a", now=110)


def test_sqlite_rate_limiter_checks_multiple_keys_atomically(tmp_path):
    from worldcore.auth.rate_limit import SQLiteAuthRateLimiter

    limiter = SQLiteAuthRateLimiter(str(tmp_path / "multi-key.sqlite3"), limit=2, window_seconds=10)
    assert limiter.allow_many(["ip:one", "email:user-a"], now=100)
    assert limiter.allow_many(["ip:two", "email:user-a"], now=101)
    assert not limiter.allow_many(["ip:three", "email:user-a"], now=102)
    assert limiter.allow("ip:three", now=102)


def test_sqlite_rate_limiter_supports_in_memory_database():
    from worldcore.auth.rate_limit import SQLiteAuthRateLimiter

    limiter = SQLiteAuthRateLimiter(":memory:", limit=1, window_seconds=10)
    assert limiter.allow("ip:memory", now=100)
    assert not limiter.allow("ip:memory", now=101)


def test_sqlite_rate_limiter_does_not_store_raw_keys(tmp_path):
    import sqlite3
    from worldcore.auth.rate_limit import SQLiteAuthRateLimiter

    path = str(tmp_path / "hashed-keys.sqlite3")
    limiter = SQLiteAuthRateLimiter(path)
    assert limiter.allow("person@example.com", now=100)
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT key_hash FROM auth_rate_limit_events").fetchall()
    assert rows and all(value[0] != "person@example.com" for value in rows)
