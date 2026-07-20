"""Unit tests for PipelineRun and ChangeEvent domain models."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.pipeline_run import PipelineRun, RunStatus


class TestPipelineRun:
    """Tests for PipelineRun model."""

    def test_default_status_is_running(self) -> None:
        run = PipelineRun()
        assert run.status == RunStatus.RUNNING

    def test_mark_completed_sets_status_and_duration(self) -> None:
        run = PipelineRun()
        run.mark_completed()
        assert run.status == RunStatus.COMPLETED
        assert run.completed_at is not None
        assert run.duration_ms is not None
        assert run.duration_ms >= 0

    def test_mark_failed_sets_status(self) -> None:
        run = PipelineRun()
        run.mark_failed()
        assert run.status == RunStatus.FAILED
        assert run.completed_at is not None

    def test_to_export_dict(self) -> None:
        run = PipelineRun(id=1, marketplaces_processed=2)
        run.mark_completed()
        d = run.to_export_dict()
        assert d["run_id"] == 1
        assert d["marketplaces_processed"] == 2
        assert d["status"] == "COMPLETED"

    def test_metadata_default_empty(self) -> None:
        run = PipelineRun()
        assert run.metadata == {}


class TestChangeEvent:
    """Tests for ChangeEvent model."""

    def test_price_drop_event(self) -> None:
        event = ChangeEvent(
            run_id=1,
            sku="DT-SUNSCREEN",
            event_type=EventType.PRICE_DROP,
            old_value="599.0",
            new_value="499.0",
            marketplace="Amazon",
            severity=Severity.MEDIUM,
        )
        assert event.event_type == EventType.PRICE_DROP
        assert event.severity == Severity.MEDIUM
        assert len(event.event_id) == 16

    def test_to_export_dict(self) -> None:
        event = ChangeEvent(
            run_id=1,
            sku="SKU1",
            event_type=EventType.OUT_OF_STOCK,
            severity=Severity.CRITICAL,
            marketplace="Flipkart",
        )
        d = event.to_export_dict()
        assert d["event_type"] == "OUT_OF_STOCK"
        assert d["severity"] == "CRITICAL"
        assert d["marketplace"] == "Flipkart"

    def test_event_id_is_unique(self) -> None:
        e1 = ChangeEvent(run_id=1, sku="A", event_type=EventType.NEW_PRODUCT)
        e2 = ChangeEvent(run_id=1, sku="A", event_type=EventType.NEW_PRODUCT)
        assert e1.event_id != e2.event_id
