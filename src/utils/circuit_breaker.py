"""Circuit breaker pattern for marketplace failure protection.

When a marketplace fails repeatedly, the circuit opens and fails fast
instead of waiting for timeouts. Auto-resets after a cooldown.

States:
    CLOSED   — Normal operation. Failures are counted.
    OPEN     — Failing fast. All requests rejected.
    HALF_OPEN — Cooldown expired. One trial request allowed.

Usage::

    breaker = CircuitBreaker(failure_threshold=5, cooldown_seconds=300)

    if not breaker.allow_request("amazon"):
        raise CircuitOpenError("Amazon circuit is open")

    try:
        result = make_request()
        breaker.record_success("amazon")
    except Exception:
        breaker.record_failure("amazon")
        raise
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Raised when a request is rejected by an open circuit."""


@dataclass
class _Circuit:
    """Internal state for a single circuit."""

    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0.0
    last_state_change: float = 0.0
    failure_threshold: int = 5
    cooldown_seconds: float = 300.0
    half_open_max: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize circuit state."""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure_time": self.last_failure_time,
        }


class CircuitBreaker:
    """Per-marketplace circuit breaker with configurable thresholds.

    Args:
        failure_threshold: Consecutive failures before opening circuit.
        cooldown_seconds: Seconds to wait before trying again.
        half_open_max: Number of trial requests in HALF_OPEN state.
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown_seconds: float = 300.0,
        half_open_max: int = 1,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._half_open_max = half_open_max
        self._circuits: dict[str, _Circuit] = {}
        self._lock = threading.Lock()

    def _get_circuit(self, marketplace: str) -> _Circuit:
        """Get or create a circuit for a marketplace."""
        with self._lock:
            if marketplace not in self._circuits:
                self._circuits[marketplace] = _Circuit(
                    failure_threshold=self._failure_threshold,
                    cooldown_seconds=self._cooldown_seconds,
                    half_open_max=self._half_open_max,
                )
            return self._circuits[marketplace]

    def allow_request(self, marketplace: str) -> bool:
        """Check if a request is allowed for a marketplace.

        Args:
            marketplace: Marketplace identifier.

        Returns:
            True if request should proceed.
        """
        circuit = self._get_circuit(marketplace)
        now = time.monotonic()

        with self._lock:
            if circuit.state == CircuitState.CLOSED:
                return True

            if circuit.state == CircuitState.OPEN:
                elapsed = now - circuit.last_failure_time
                if elapsed >= circuit.cooldown_seconds:
                    circuit.state = CircuitState.HALF_OPEN
                    circuit.last_state_change = now
                    circuit.success_count = 0
                    return True
                return False

            if circuit.state == CircuitState.HALF_OPEN:
                return circuit.success_count < circuit.half_open_max

        return False

    def record_success(self, marketplace: str) -> None:
        """Record a successful request.

        Transitions HALF_OPEN → CLOSED on enough successes.
        """
        circuit = self._get_circuit(marketplace)
        now = time.monotonic()

        with self._lock:
            if circuit.state == CircuitState.HALF_OPEN:
                circuit.success_count += 1
                if circuit.success_count >= circuit.half_open_max:
                    circuit.state = CircuitState.CLOSED
                    circuit.failure_count = 0
                    circuit.success_count = 0
                    circuit.last_state_change = now
            elif circuit.state == CircuitState.CLOSED:
                circuit.failure_count = 0

    def record_failure(self, marketplace: str) -> None:
        """Record a failed request.

        Transitions CLOSED → OPEN on threshold breach.
        Transitions HALF_OPEN → OPEN on any failure.
        """
        circuit = self._get_circuit(marketplace)
        now = time.monotonic()

        with self._lock:
            circuit.failure_count += 1
            circuit.last_failure_time = now

            if circuit.state == CircuitState.HALF_OPEN:
                circuit.state = CircuitState.OPEN
                circuit.last_state_change = now
            elif circuit.state == CircuitState.CLOSED:
                if circuit.failure_count >= circuit.failure_threshold:
                    circuit.state = CircuitState.OPEN
                    circuit.last_state_change = now

    def get_state(self, marketplace: str) -> CircuitState:
        """Return current state for a marketplace."""
        circuit = self._get_circuit(marketplace)
        # Check for OPEN → HALF_OPEN transition
        now = time.monotonic()
        with self._lock:
            if circuit.state == CircuitState.OPEN:
                elapsed = now - circuit.last_failure_time
                if elapsed >= circuit.cooldown_seconds:
                    circuit.state = CircuitState.HALF_OPEN
                    circuit.last_state_change = now
                    circuit.success_count = 0
            return circuit.state

    def status(self) -> dict[str, dict[str, Any]]:
        """Return status of all circuits."""
        with self._lock:
            return {
                name: circuit.to_dict()
                for name, circuit in self._circuits.items()
            }

    def reset(self, marketplace: str | None = None) -> None:
        """Reset circuit(s) to CLOSED state.

        Args:
            marketplace: Specific marketplace to reset, or None for all.
        """
        with self._lock:
            if marketplace:
                if marketplace in self._circuits:
                    self._circuits[marketplace].state = CircuitState.CLOSED
                    self._circuits[marketplace].failure_count = 0
                    self._circuits[marketplace].success_count = 0
            else:
                for circuit in self._circuits.values():
                    circuit.state = CircuitState.CLOSED
                    circuit.failure_count = 0
                    circuit.success_count = 0
