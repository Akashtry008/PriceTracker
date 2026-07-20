"""Global rate limiter with per-marketplace isolation.

Token-bucket algorithm with configurable requests/minute, exponential
backoff, and jitter. Centralizes rate limiting so scrapers don't
independently retry and compound load.

Usage::

    limiter = RateLimiter(default_rpm=30)

    # Wait for permission before making a request
    limiter.acquire("amazon")
    response = requests.get(url)

    # Or use as context manager
    with limiter.limit("nykaa"):
        response = requests.get(url)
"""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class TokenBucket:
    """Thread-safe token bucket for rate limiting.

    Attributes:
        max_tokens: Maximum burst capacity.
        refill_rate: Tokens added per second.
    """

    max_tokens: float
    refill_rate: float  # tokens per second

    def __post_init__(self) -> None:
        self._tokens = self.max_tokens
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        """Add tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self.max_tokens, self._tokens + elapsed * self.refill_rate)
        self._last_refill = now

    def acquire(self, tokens: float = 1.0, blocking: bool = True) -> float:
        """Attempt to acquire tokens.

        Args:
            tokens: Number of tokens to consume.
            blocking: If True, wait until tokens available.

        Returns:
            Wait time in seconds (0 if no wait needed).
        """
        wait_time = 0.0
        with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return 0.0
            if not blocking:
                raise _RateLimitExceeded(
                    f"Rate limit: {self._tokens:.1f} tokens available, {tokens:.1f} needed"
                )
            deficit = tokens - self._tokens
            wait_time = deficit / self.refill_rate

        # Sleep outside the lock
        if wait_time > 0:
            time.sleep(wait_time)

        with self._lock:
            self._refill()
            self._tokens -= tokens
            return wait_time

    @property
    def available_tokens(self) -> float:
        """Current token count."""
        with self._lock:
            self._refill()
            return self._tokens


class _RateLimitExceeded(Exception):
    """Raised when non-blocking acquire fails."""


@dataclass
class _BackoffState:
    """Tracks exponential backoff state per marketplace."""

    consecutive_failures: int = 0
    last_failure_time: float = 0.0
    base_wait: float = 1.0
    max_wait: float = 60.0

    @property
    def current_wait(self) -> float:
        """Compute exponential backoff with jitter."""
        if self.consecutive_failures == 0:
            return 0.0
        exponential = min(
            self.base_wait * (2 ** (self.consecutive_failures - 1)),
            self.max_wait,
        )
        jitter = random.uniform(0, exponential * 0.1)
        return exponential + jitter

    def record_failure(self) -> None:
        """Increment failure count."""
        self.consecutive_failures += 1
        self.last_failure_time = time.monotonic()

    def reset(self) -> None:
        """Reset after a successful request."""
        self.consecutive_failures = 0


class RateLimiter:
    """Global rate limiter with per-marketplace buckets and backoff.

    Args:
        default_rpm: Default requests per minute for all marketplaces.
        marketplaces: Dict of marketplace-specific RPM overrides.
    """

    def __init__(
        self,
        default_rpm: float = 30.0,
        marketplaces: dict[str, float] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, TokenBucket] = {}
        self._backoff: dict[str, _BackoffState] = {}

        # Register default bucket
        self._create_bucket("_default", default_rpm)

        # Register marketplace-specific buckets
        for name, rpm in (marketplaces or {}).items():
            self._create_bucket(name, rpm)

    def _create_bucket(self, name: str, rpm: float) -> None:
        """Create a token bucket for a marketplace."""
        tokens_per_second = rpm / 60.0
        self._buckets[name] = TokenBucket(
            max_tokens=rpm,  # burst = 1 minute worth
            refill_rate=tokens_per_second,
        )
        self._backoff[name] = _BackoffState()

    def _get_bucket(self, marketplace: str) -> TokenBucket:
        """Get or create a bucket for a marketplace."""
        with self._lock:
            if marketplace not in self._buckets:
                # Use default RPM from _default bucket
                default = self._buckets["_default"]
                self._create_bucket(marketplace, default.refill_rate * 60)
            return self._buckets[marketplace]

    def acquire(self, marketplace: str = "_default", blocking: bool = True) -> float:
        """Wait for rate limit permission.

        Args:
            marketplace: Marketplace name for isolated bucket.
            blocking: If False, raises on limit.

        Returns:
            Wait time in seconds.
        """
        bucket = self._get_bucket(marketplace)
        return bucket.acquire(blocking=blocking)

    def wait_for_backoff(self, marketplace: str) -> float:
        """Wait for exponential backoff after a failure.

        Args:
            marketplace: Marketplace that failed.

        Returns:
            Actual wait time in seconds.
        """
        with self._lock:
            if marketplace not in self._backoff:
                self._backoff[marketplace] = _BackoffState()
            state = self._backoff[marketplace]
            wait = state.current_wait
            state.record_failure()

        if wait > 0:
            time.sleep(wait)
        return wait

    def record_success(self, marketplace: str) -> None:
        """Reset backoff after a successful request."""
        with self._lock:
            if marketplace in self._backoff:
                self._backoff[marketplace].reset()

    def limit(self, marketplace: str = "_default") -> _RateLimitContext:
        """Context manager that enforces rate limiting.

        Usage::

            with limiter.limit("amazon"):
                response = requests.get(url)
        """
        return _RateLimitContext(self, marketplace)

    def status(self) -> dict[str, dict[str, float]]:
        """Return current token levels for all marketplaces."""
        result = {}
        for name, bucket in self._buckets.items():
            if name == "_default":
                continue
            result[name] = {
                "available_tokens": round(bucket.available_tokens, 2),
                "max_tokens": bucket.max_tokens,
                "refill_rate_per_sec": round(bucket.refill_rate, 4),
            }
        return result


class _RateLimitContext:
    """Context manager for rate-limited operations."""

    def __init__(self, limiter: RateLimiter, marketplace: str) -> None:
        self._limiter = limiter
        self._marketplace = marketplace

    def __enter__(self) -> _RateLimitContext:
        self._limiter.acquire(self._marketplace)
        return self

    def __exit__(self, *args: Any) -> None:
        pass
