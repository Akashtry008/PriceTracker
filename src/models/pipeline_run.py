"""Domain model for pipeline execution tracking."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class RunStatus(StrEnum):
    """Pipeline execution status lifecycle."""

    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class PipelineRun(BaseModel):
    """Immutable record of a single pipeline execution.

    Captures timing, counts, status, and metadata for every run.
    Created with status=RUNNING, transitioned to COMPLETED or FAILED.
    """

    id: int | None = Field(default=None, description="Auto-incremented run ID.")
    started_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the run started.",
    )
    completed_at: datetime | None = Field(
        default=None,
        description="UTC timestamp when the run completed or failed.",
    )
    status: RunStatus = Field(
        default=RunStatus.RUNNING,
        description="Current run status.",
    )
    marketplaces_processed: int = Field(
        default=0, ge=0, description="Number of marketplaces processed."
    )
    products_discovered: int = Field(
        default=0, ge=0, description="Products found during discovery."
    )
    snapshots_scraped: int = Field(
        default=0, ge=0, description="Snapshots captured during scraping."
    )
    normalized_products: int = Field(
        default=0, ge=0, description="Products after normalization."
    )
    change_events_generated: int = Field(
        default=0, ge=0, description="Change events detected."
    )
    discovery_errors: int = Field(
        default=0, ge=0, description="Errors during discovery phase."
    )
    scraping_errors: int = Field(
        default=0, ge=0, description="Errors during scraping phase."
    )
    normalization_errors: int = Field(
        default=0, ge=0, description="Errors during normalization phase."
    )
    comparison_errors: int = Field(
        default=0, ge=0, description="Errors during comparison phase."
    )
    duration_ms: float | None = Field(
        default=None, ge=0, description="Total execution duration in milliseconds."
    )
    git_commit: str | None = Field(
        default=None, description="Git commit hash at execution time."
    )
    app_version: str | None = Field(
        default=None, description="Application version string."
    )
    claude_model: str | None = Field(
        default=None, description="Claude model used for normalization."
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional run metadata."
    )

    def mark_completed(self) -> None:
        """Transition to COMPLETED status with timestamp."""
        self.status = RunStatus.COMPLETED
        self.completed_at = datetime.now(timezone.utc)
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000

    def mark_failed(self) -> None:
        """Transition to FAILED status with timestamp."""
        self.status = RunStatus.FAILED
        self.completed_at = datetime.now(timezone.utc)
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.duration_ms = delta.total_seconds() * 1000

    def to_export_dict(self) -> dict[str, str | float | int | None]:
        """Serialize to a flat dict suitable for CSV/JSON export."""
        return {
            "run_id": self.id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "status": self.status.value,
            "marketplaces_processed": self.marketplaces_processed,
            "products_discovered": self.products_discovered,
            "snapshots_scraped": self.snapshots_scraped,
            "normalized_products": self.normalized_products,
            "change_events_generated": self.change_events_generated,
            "discovery_errors": self.discovery_errors,
            "scraping_errors": self.scraping_errors,
            "normalization_errors": self.normalization_errors,
            "comparison_errors": self.comparison_errors,
            "duration_ms": self.duration_ms,
            "git_commit": self.git_commit,
            "app_version": self.app_version,
            "claude_model": self.claude_model,
        }
