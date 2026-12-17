"""Authentication request throttle tests."""
from worldcore.auth.rate_limit import AuthRateLimiter

def test_sliding_window_limit_and_expiry():
    limiter=AuthRateLimiter(limit=2,window_seconds=10)
    assert limiter.allow("client",now=100)
    assert limiter.allow("client",now=101)
    assert not limiter.allow("client",now=102)
    assert limiter.allow("client",now=111)

def test_rate_limit_isolated_by_client_key():
    limiter=AuthRateLimiter(limit=1,window_seconds=60)
    assert limiter.allow("a",now=1)
    assert not limiter.allow("a",now=2)
    assert limiter.allow("b",now=2)
