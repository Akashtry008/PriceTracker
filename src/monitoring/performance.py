"""Performance tracking and statistics for pipeline operations.

Records timing samples for specific operations (discovery, scraping,
Claude API calls, Sheets writes) and computes summary statistics:
mean, median, p95, min, max per operation category.

Usage::

    perf = PerformanceTracker()
    perf.start("scrape_amazon")
    # ... do work ...
    perf.stop("scrape_amazon")

    stats = perf.summary()
    print(stats["scrape_amazon"]["mean_ms"])
"""

from __future__ import annotations

import statistics
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import json


@dataclass
class TimingSample:
    """A single timing measurement.

    Attributes:
        operation: Operation name.
        duration_ms: Duration in milliseconds.
        timestamp: Wall-clock timestamp.
        metadata: Optional contextual data.
    """

    operation: str
    duration_ms: float
    timestamp: float
    metadata: dict[str, Any] = field(default_factory=dict)


class PerformanceTracker:
    """Thread-safe performance data collector.

    Accumulates timing samples for named operations and computes
    aggregate statistics on demand.
    """

    _instance: PerformanceTracker | None = None
    _lock_class = threading.Lock()

    def __new__(cls) -> PerformanceTracker:
        if cls._instance is None:
            with cls._lock_class:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._initialized = False
                    cls._instance = inst
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._lock = threading.Lock()
        self._active: dict[str, float] = {}
        self._samples: dict[str, list[TimingSample]] = {}
        self.reset()

    def reset(self) -> None:
        """Clear all recorded samples."""
        self._reset_unlocked()

    def _reset_unlocked(self) -> None:
        """Clear internals without acquiring the lock (caller must hold it)."""
        self._active.clear()
        self._samples.clear()

    def start(self, operation: str, metadata: dict[str, Any] | None = None) -> None:
        """Begin timing an operation.

        Args:
            operation: Unique operation name (e.g. ``scrape_amazon``).
            metadata: Optional context attached to the sample.
        """
        key = f"{operation}_{id(metadata) if metadata else ''}"
        with self._lock:
            self._active[key] = time.monotonic()

    def stop(self, operation: str, metadata: dict[str, Any] | None = None) -> float:
        """Stop timing and record the sample.

        Args:
            operation: Must match a prior ``start()`` call.
            metadata: Optional context attached to the sample.

        Returns:
            Duration in milliseconds.

        Raises:
            KeyError: If ``operation`` was not started.
        """
        key = f"{operation}_{id(metadata) if metadata else ''}"
        with self._lock:
            if key not in self._active:
                return 0.0
            start = self._active.pop(key)
            duration_ms = (time.monotonic() - start) * 1000

            sample = TimingSample(
                operation=operation,
                duration_ms=duration_ms,
                timestamp=time.time(),
                metadata=metadata or {},
            )
            if operation not in self._samples:
                self._samples[operation] = []
            self._samples[operation].append(sample)
            return duration_ms

    def record(self, operation: str, duration_ms: float, **kwargs: Any) -> None:
        """Directly record a timing sample without start/stop.

        Args:
            operation: Operation name.
            duration_ms: Duration in milliseconds.
            **kwargs: Additional metadata.
        """
        sample = TimingSample(
            operation=operation,
            duration_ms=duration_ms,
            timestamp=time.time(),
            metadata=kwargs,
        )
        with self._lock:
            if operation not in self._samples:
                self._samples[operation] = []
            self._samples[operation].append(sample)

    def get_samples(self, operation: str) -> list[TimingSample]:
        """Return raw timing samples for an operation."""
        with self._lock:
            return list(self._samples.get(operation, []))

    def summary(self) -> dict[str, dict[str, float]]:
        """Compute summary statistics per operation.

        Returns:
            Dict mapping operation name to stats dict with keys:
            ``count``, ``mean_ms``, ``median_ms``, ``min_ms``,
            ``max_ms``, ``p95_ms``, ``total_ms``.
        """
        result: dict[str, dict[str, float]] = {}
        with self._lock:
            for operation, samples in self._samples.items():
                durations = [s.duration_ms for s in samples]
                if not durations:
                    continue
                sorted_d = sorted(durations)
                count = len(sorted_d)
                result[operation] = {
                    "count": count,
                    "mean_ms": round(statistics.mean(durations), 2),
                    "median_ms": round(statistics.median(durations), 2),
                    "min_ms": round(min(durations), 2),
                    "max_ms": round(max(durations), 2),
                    "p95_ms": round(
                        sorted_d[int(count * 0.95)] if count > 1 else sorted_d[0],
                        2,
                    ),
                    "total_ms": round(sum(durations), 2),
                }
        return result

    def to_dict(self) -> dict[str, Any]:
        """Serialize all performance data to a JSON-compatible dict."""
        return {
            "summary": self.summary(),
            "samples": {
                op: [
                    {
                        "duration_ms": round(s.duration_ms, 2),
                        "timestamp": s.timestamp,
                        "metadata": s.metadata,
                    }
                    for s in samples
                ]
                for op, samples in self._samples.items()
            },
        }

    def export_json(self, path: Path) -> None:
        """Write performance data to a JSON file.

        Args:
            path: Output file path.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.to_dict()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)

    @classmethod
    def reset_singleton(cls) -> None:
        """Reset the singleton instance (for testing)."""
        with cls._lock_class:
            if cls._instance is not None:
                with cls._instance._lock:
                    cls._instance._reset_unlocked()
                cls._instance = None


class PhaseTimer:
    """Convenience decorator/context-manager for timing phases.

    Usage as context manager::

        with PhaseTimer(perf, "discovery", marketplace="Amazon"):
            products = engine.discover()

    Usage as decorator::

        @PhaseTimer.decorate(perf, "scraping")
        def scrape_products(engine, products):
            return engine.scrape(products)
    """

    def __init__(
        self,
        tracker: PerformanceTracker,
        operation: str,
        **metadata: Any,
    ) -> None:
        self._tracker = tracker
        self._operation = operation
        self._metadata = metadata

    def __enter__(self) -> PhaseTimer:
        self._tracker.start(self._operation, self._metadata)
        return self

    def __exit__(self, *args: Any) -> None:
        self._tracker.stop(self._operation, self._metadata)

    @classmethod
    def decorate(
        cls,
        tracker: PerformanceTracker,
        operation: str,
        **metadata: Any,
    ) -> Any:
        """Decorator that times a function call."""

        def decorator(func: Any) -> Any:
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                with cls(tracker, operation, **metadata):
                    return func(*args, **kwargs)

            return wrapper

        return decorator
