import httpx
import pytest

from app.bureau_client import BureauClient, BureauError, BureauUnavailable, CircuitBreaker


def client_with(handler, **kw) -> BureauClient:
    return BureauClient("http://bureau", "k", transport=httpx.MockTransport(handler),
                        sleep=lambda s: None, **kw)


OK = {"report_id": "R", "score": 720, "open_tradelines": 2, "delinquencies_24m": 0}


def test_retries_transient_errors_then_succeeds():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json=OK)

    report = client_with(handler, max_attempts=3).get_report("u1", "1990-01-01", "M3J1P3")
    assert report.score == 720
    assert len(calls) == 3


def test_retries_on_timeout():
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(200, json=OK)

    assert client_with(handler).get_report("u1", "1990-01-01", "M3J1P3").score == 720
    assert len(calls) == 2


def test_does_not_retry_client_errors():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(422, json={"code": "VALIDATION_ERROR"})

    with pytest.raises(BureauError):
        client_with(handler, max_attempts=3).get_report("u1", "1990-01-01", "M3J1P3")
    assert len(calls) == 1


def test_gives_up_after_max_attempts():
    with pytest.raises(BureauUnavailable):
        client_with(lambda r: httpx.Response(500), max_attempts=2).get_report("u1", "1990-01-01", "M3J1P3")


def test_circuit_opens_then_half_opens_after_cooldown():
    now = [0.0]
    breaker = CircuitBreaker(failure_threshold=2, reset_after_s=30, clock=lambda: now[0])
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503)

    c = client_with(handler, max_attempts=1, breaker=breaker)
    for _ in range(2):
        with pytest.raises(BureauUnavailable):
            c.get_report("u1", "1990-01-01", "M3J1P3")
    assert breaker.state == "open"

    # While open, we fail fast without calling the partner at all.
    with pytest.raises(BureauUnavailable, match="circuit breaker open"):
        c.get_report("u1", "1990-01-01", "M3J1P3")
    assert len(calls) == 2

    now[0] = 31.0
    assert breaker.state == "half-open"
    breaker.record_success()
    assert breaker.state == "closed"
