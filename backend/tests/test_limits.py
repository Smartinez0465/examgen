import pytest
from fastapi import HTTPException

from app.limits import RateLimiter


def limiter(limit=3):
    now = [0.0]
    return RateLimiter(limit, 3600, clock=lambda: now[0]), now


def refused(rl, key="a") -> str:
    with pytest.raises(HTTPException) as e:
        rl.check(key)
    assert e.value.status_code == 429
    return e.value.detail


def test_allows_up_to_limit():
    rl, _ = limiter()
    for _ in range(3):
        rl.check("a")
    refused(rl)


def test_limit_resets_after_window():
    rl, now = limiter()
    for _ in range(3):
        rl.check("a")
    now[0] = 3601
    rl.check("a")


def test_retry_minutes_rounds_up():
    rl, now = limiter()
    for _ in range(3):
        rl.check("a")
    assert refused(rl) == "Too many requests. Try again in 60 minutes."
    now[0] = 3599.5
    assert refused(rl) == "Too many requests. Try again in 1 minutes."


def test_limits_are_per_user():
    rl, _ = limiter(1)
    rl.check("a")
    rl.check("b")
    refused(rl, "a")
    refused(rl, "b")


def test_refused_request_is_not_counted():
    rl, now = limiter(1)
    rl.check("a")
    now[0] = 1800
    refused(rl)
    now[0] = 3601   # would still be refused if the call at 1800 had been recorded
    rl.check("a")
