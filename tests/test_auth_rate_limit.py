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
