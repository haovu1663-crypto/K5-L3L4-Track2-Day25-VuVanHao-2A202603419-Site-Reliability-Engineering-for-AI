"""Gateway reliability policy (Parts B and C). Standard library only."""
from __future__ import annotations

import random
import threading
import time

CONFIG = {
    "primary_model": "main-large",
    "fallback_model": "fallback-small",
    "max_attempts": 3,               # 1 try + 2 retries; more just multiplies load on a sick provider
    "request_timeout_s": 1.5,        # W=0.39s normally; ~4x W so hung calls leave room to retry/fallback; verify with chaos
    "max_inflight": 16,              # Little: 6 slots + (800-125ms)/(0.39s/6) ~= 6+10
    "tenant_rate_per_s": 9.0,        # shop 8 req/s < rate; rate+5 <= ITPM cap 13.9 req/s
    "tenant_burst": 8,               # noisy drains it in ~0.4s; covers Poisson clumps of shop
    "breaker_failure_threshold": 5,
    "breaker_reset_s": 2.0,
}

# Extra shedding knobs (tune against the TTFT SLO).
SHED_P95_TTFT_MS = 500.0
BACKOFF_BASE_S = 0.1
BACKOFF_CAP_S = 1.0


# ---------------------------------------------------------------- B1
def backoff_delay(attempt: int, retry_after_s: float | None, rng: random.Random) -> float:
    """Exponential backoff with full jitter, honouring retry-after, capped."""
    ceiling = min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2 ** max(0, attempt - 1)))
    delay = rng.uniform(0.0, ceiling)
    if retry_after_s is not None and retry_after_s > 0:
        # Respect the provider's hint, but never let it blow the SLO by itself.
        delay = max(delay, min(retry_after_s, BACKOFF_CAP_S))
    return delay


def is_retryable(status: int) -> bool:
    """Transient failures only: timeouts, rate limits, 5xx. Never other 4xx
    (the request itself is bad; retrying can't help)."""
    return status in (408, 429, 500, 502, 503, 504)


# ---------------------------------------------------------------- B2
class CircuitBreaker:
    """closed -> open (N consecutive failures) -> half-open after reset_s
    (exactly one probe) -> closed on success / open on failure."""

    def __init__(self, failure_threshold: int, reset_s: float):
        self.failure_threshold = failure_threshold
        self.reset_s = reset_s
        self.state = "closed"
        self._failures = 0
        self._opened_at = 0.0
        self._probe_in_flight = False
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            if self.state == "closed":
                return True
            if self.state == "open":
                if time.monotonic() - self._opened_at >= self.reset_s:
                    self.state = "half-open"
                    self._probe_in_flight = True
                    return True
                return False
            # half-open: only the single probe is allowed through
            if not self._probe_in_flight:
                self._probe_in_flight = True
                return True
            return False

    def record(self, success: bool) -> None:
        with self._lock:
            if success:
                self._failures = 0
                self._probe_in_flight = False
                self.state = "closed"
                return
            if self.state == "half-open":
                self._trip()
                return
            self._failures += 1
            if self.state == "closed" and self._failures >= self.failure_threshold:
                self._trip()

    def _trip(self) -> None:
        self.state = "open"
        self._opened_at = time.monotonic()
        self._probe_in_flight = False
        self._failures = 0


# ---------------------------------------------------------------- C1
class TokenBucket:
    """Thread-safe token bucket, refilled lazily on each call."""

    def __init__(self, rate_per_s: float, burst: int):
        self.rate_per_s = rate_per_s
        self.burst = burst
        self.lock = threading.Lock()
        self._tokens = float(burst)
        self._last = time.monotonic()

    def allow(self) -> bool:
        with self.lock:
            t = time.monotonic()
            self._tokens = min(self.burst, self._tokens + (t - self._last) * self.rate_per_s)
            self._last = t
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True
            return False


# ---------------------------------------------------------------- C2
def should_shed(inflight: int, recent_p95_ttft_ms: float | None) -> bool:
    """Shed at the hard concurrency cap, or when latency is already over
    budget AND the gateway is at least half loaded (so a single slow request
    on an idle gateway doesn't trigger shedding)."""
    cap = CONFIG["max_inflight"]
    if inflight >= cap:
        return True
    if recent_p95_ttft_ms is not None and recent_p95_ttft_ms > SHED_P95_TTFT_MS and inflight >= cap // 2:
        return True
    return False


def now() -> float:
    return time.monotonic()