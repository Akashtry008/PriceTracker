"""Structured metrics collection for pipeline observability.

Tracks per-phase timing, product counts, error counts, and pipeline
duration. Thread-safe singleton that accumulates metrics across a single
pipeline run and exports to ``metrics.json``.

Usage::

    metrics = MetricsCollector()
    metrics.start_run(run_id="abc-123")

    with metrics.track_phase("discovery", marketplace="Amazon"):
        products = engine.discover()

    metrics.record_products("discovery", len(products))
    metrics.export_json(Path("reports/metrics.json"))
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class PhaseMetric:
    """Metrics for a single pipeline phase.

    Attributes:
        name: Phase identifier (e.g. ``discovery``, ``normalization``).
        marketplace: Marketplace name if phase is marketplace-specific.
        start_time: Monotonic timestamp when phase started.
        end_time: Monotonic timestamp when phase ended.
        duration_ms: Wall-clock duration in milliseconds.
        status: ``success``, ``failure``, or ``skipped``.
        products_count: Number of products processed.
        errors_count: Number of errors encountered.
        metadata: Arbitrary key-value pairs for phase-specific data.
    """

    name: str
    marketplace: str = ""
    start_time: float = 0.0
    end_time: float = 0.0
    duration_ms: float = 0.0
    status: str = "success"
    products_count: int = 0
    errors_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict."""
        return {
            "name": self.name,
            "marketplace": self.marketplace,
            "duration_ms": round(self.duration_ms, 2),
            "status": self.status,
            "products_count": self.products_count,
            "errors_count": self.errors_count,
            "metadata": self.metadata,
        }


class MetricsCollector:
    """Singleton collector for pipeline run metrics.

    Thread-safe: uses a lock to guard concurrent writes from
    async/threaded marketplace operations.
    """

    _instance: MetricsCollector | None = None
    _lock_class = threading.Lock()

    def __new__(cls) -> MetricsCollector:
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
        self.reset()

    def reset(self) -> None:
        """Reset all metrics for a new pipeline run."""
        self._reset_unlocked()

    def _reset_unlocked(self) -> None:
        """Reset internals without acquiring the lock (caller must hold it)."""
        self.run_id = ""
        self.start_time = 0.0
        self.end_time = 0.0
        self.phases = []
        self.total_products_discovered = 0
        self.total_products_scraped = 0
        self.total_normalized = 0
        self.total_change_events = 0
        self.total_errors = 0
        self.email_sent = False
        self.google_sheet_updated = False
        self.marketplaces_processed = []

    def start_run(self, run_id: str) -> None:
        """Mark the start of a pipeline run.

        Args:
            run_id: Unique identifier for this run.
        """
        with self._lock:
            self._reset_unlocked()
            self.run_id = run_id
            self.start_time = time.monotonic()

    def end_run(self) -> None:
        """Mark the end of the pipeline run."""
        with self._lock:
            self.end_time = time.monotonic()

    def start_phase(
        self,
        name: str,
        marketplace: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> int:
        """Begin tracking a phase. Returns the phase index.

        Args:
            name: Phase name (e.g. ``discovery``, ``normalization``).
            marketplace: Marketplace name if applicable.
            metadata: Optional phase-specific metadata.

        Returns:
            Index of the newly created PhaseMetric.
        """
        phase = PhaseMetric(
            name=name,
            marketplace=marketplace,
            start_time=time.monotonic(),
            metadata=metadata or {},
        )
        with self._lock:
            self.phases.append(phase)
            return len(self.phases) - 1

    def end_phase(
        self,
        index: int,
        status: str = "success",
        products_count: int = 0,
        errors_count: int = 0,
    ) -> None:
        """Complete tracking for a phase.

        Args:
            index: Phase index returned by ``start_phase``.
            status: ``success``, ``failure``, or ``skipped``.
            products_count: Number of products processed.
            errors_count: Number of errors encountered.
        """
        with self._lock:
            if index < len(self.phases):
                phase = self.phases[index]
                phase.end_time = time.monotonic()
                phase.duration_ms = (phase.end_time - phase.start_time) * 1000
                phase.status = status
                phase.products_count = products_count
                phase.errors_count = errors_count
                self.total_errors += errors_count

    def record_products(self, category: str, count: int) -> None:
        """Record a product count metric.

        Args:
            category: ``discovered``, ``scraped``, or ``normalized``.
            count: Number of products.
        """
        with self._lock:
            if category == "discovered":
                self.total_products_discovered = count
            elif category == "scraped":
                self.total_products_scraped = count
            elif category == "normalized":
                self.total_normalized = count

    def record_change_events(self, count: int) -> None:
        """Record change event count."""
        with self._lock:
            self.total_change_events = count

    def record_marketplace(self, name: str) -> None:
        """Record a marketplace as processed."""
        with self._lock:
            if name not in self.marketplaces_processed:
                self.marketplaces_processed.append(name)

    def track_phase(
        self,
        name: str,
        marketplace: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> _PhaseContextManager:
        """Context manager that tracks a phase automatically.

        Usage::

            with metrics.track_phase("scraping", marketplace="Amazon"):
                snapshots = scraper.scrape(products)
        """
        return _PhaseContextManager(self, name, marketplace, metadata)

    @property
    def duration_seconds(self) -> float:
        """Total pipeline duration in seconds."""
        if self.start_time == 0:
            return 0.0
        end = self.end_time if self.end_time > 0 else time.monotonic()
        return end - self.start_time

    @property
    def products_per_minute(self) -> float:
        """Scraping throughput: products per minute."""
        duration = self.duration_seconds
        if duration <= 0:
            return 0.0
        return (self.total_products_scraped / duration) * 60

    def to_dict(self) -> dict[str, Any]:
        """Serialize all metrics to a JSON-compatible dict."""
        with self._lock:
            return {
                "run_id": self.run_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": round(self.duration_seconds, 2),
                "total_products_discovered": self.total_products_discovered,
                "total_products_scraped": self.total_products_scraped,
                "total_normalized": self.total_normalized,
                "total_change_events": self.total_change_events,
                "total_errors": self.total_errors,
                "products_per_minute": round(self.products_per_minute, 1),
                "email_sent": self.email_sent,
                "google_sheet_updated": self.google_sheet_updated,
                "marketplaces_processed": self.marketplaces_processed,
                "phases": [p.to_dict() for p in self.phases],
            }

    def export_json(self, path: Path) -> None:
        """Write metrics to a JSON file.

        Args:
            path: Output file path. Parent directories are created.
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


class _PhaseContextManager:
    """Context manager wrapper for ``MetricsCollector.track_phase``."""

    def __init__(
        self,
        collector: MetricsCollector,
        name: str,
        marketplace: str,
        metadata: dict[str, Any] | None,
    ) -> None:
        self._collector = collector
        self._name = name
        self._marketplace = marketplace
        self._metadata = metadata
        self._index: int = 0
        self._exc_type: type | None = None

    def __enter__(self) -> _PhaseContextManager:
        self._index = self._collector.start_phase(
            self._name, self._marketplace, self._metadata
        )
        return self

    def __exit__(
        self,
        exc_type: type | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        status = "failure" if exc_type is not None else "success"
        self._collector.end_phase(
            self._index,
            status=status,
            errors_count=1 if exc_type is not None else 0,
        )
