"""Resilient client for the third-party credit bureau.

External partners fail. This client:
  * enforces a per-request timeout,
  * retries transient failures (timeouts, 5xx, 429) with exponential backoff + jitter,
  * never retries client errors (4xx) because they will fail the same way again,
  * trips a circuit breaker after repeated failures so we stop hammering a
    partner that is down, and fail fast instead of tying up our own workers.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from .observability import metrics

log = logging.getLogger("lendflow.bureau")


class BureauError(Exception):
    """Non-retryable error: our request was wrong (bug or bad data)."""


class BureauUnavailable(Exception):
    """Transient: partner is down or the circuit is open. Safe to retry later."""


@dataclass(frozen=True)
class CreditReport:
    report_id: str
    score: int
    open_tradelines: int
    delinquencies: int


class CircuitBreaker:
    """Minimal closed -> open -> half-open breaker."""

    def __init__(self, failure_threshold: int = 5, reset_after_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic):
        self.failure_threshold = failure_threshold
        self.reset_after_s = reset_after_s
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "closed"
            if self._clock() - self._opened_at >= self.reset_after_s:
                return "half-open"
            return "open"

    def allow(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._opened_at = self._clock()


class BureauClient:
    def __init__(self, base_url: str, api_key: str, *, timeout_s: float = 2.0,
                 max_attempts: int = 3, backoff_base_s: float = 0.2,
                 breaker: CircuitBreaker | None = None,
                 transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport,
                                  headers={"X-Partner-Key": api_key})
        self.max_attempts = max_attempts
        self.backoff_base_s = backoff_base_s
        self.breaker = breaker or CircuitBreaker()
        self._sleep = sleep

    def close(self) -> None:
        self._http.close()

    def get_report(self, applicant_id: str, date_of_birth: str, postal_code: str,
                   correlation_id: str = "") -> CreditReport:
        if not self.breaker.allow():
            metrics.inc("bureau_calls_total", outcome="circuit_open")
            raise BureauUnavailable("circuit breaker open")

        payload = {"applicant_id": applicant_id, "date_of_birth": date_of_birth,
                   "postal_code": postal_code}
        last_error = "unknown"

        for attempt in range(1, self.max_attempts + 1):
            try:
                resp = self._http.post("/v1/credit-reports", json=payload,
                                       headers={"X-Correlation-ID": correlation_id})
            except httpx.TransportError as exc:  # timeouts, connection refused, etc.
                last_error = type(exc).__name__
            else:
                if resp.status_code == 200:
                    self.breaker.record_success()
                    metrics.inc("bureau_calls_total", outcome="success")
                    body = resp.json()
                    return CreditReport(body["report_id"], body["score"],
                                        body["open_tradelines"], body["delinquencies_24m"])
                if resp.status_code < 500 and resp.status_code != 429:
                    metrics.inc("bureau_calls_total", outcome="client_error")
                    raise BureauError(f"bureau rejected request: {resp.status_code} {resp.text[:200]}")
                last_error = f"HTTP {resp.status_code}"

            log.warning("bureau call failed", extra={"attempt": attempt, "error": last_error,
                                                     "correlation_id": correlation_id})
            if attempt < self.max_attempts:
                # Exponential backoff with jitter avoids synchronized retry storms.
                delay = self.backoff_base_s * (2 ** (attempt - 1))
                self._sleep(delay + random.uniform(0, delay / 2))

        self.breaker.record_failure()
        metrics.inc("bureau_calls_total", outcome="unavailable")
        raise BureauUnavailable(f"bureau unavailable after {self.max_attempts} attempts: {last_error}")
