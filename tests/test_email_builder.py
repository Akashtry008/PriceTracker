"""Tests for EmailBuilder."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.email.email_builder import EmailBuilder
from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.pipeline_run import PipelineRun, RunStatus


def _run(**overrides) -> PipelineRun:
    defaults = dict(
        id=1,
        status=RunStatus.COMPLETED,
        marketplaces_processed=2,
        normalized_products=50,
        duration_ms=120_000,
        claude_model="claude-sonnet-4-20250514",
        app_version="1.0.0",
        git_commit="abc123def456",
    )
    defaults.update(overrides)
    return PipelineRun(**defaults)


def _event(
    event_type: EventType = EventType.PRICE_DROP,
    severity: Severity = Severity.MEDIUM,
    old_value: str = "599",
    new_value: str = "499",
    marketplace: str = "Amazon",
    sku: str = "DT-SUN",
) -> ChangeEvent:
    return ChangeEvent(
        sku=sku,
        run_id=1,
        event_type=event_type,
        severity=severity,
        old_value=old_value,
        new_value=new_value,
        marketplace=marketplace,
    )


class TestEmailBuilder:
    """Tests for EmailBuilder.build()."""

    def setup_method(self) -> None:
        self.builder = EmailBuilder("Dermatouch", app_version="1.0.0")

    def test_empty_events(self) -> None:
        digest = self.builder.build(_run(), [])
        assert digest.summary.total_events == 0
        assert digest.sections == []
        assert "No Changes" in digest.subject

    def test_price_drops_section(self) -> None:
        events = [_event(EventType.PRICE_DROP), _event(EventType.PRICE_DROP, sku="DT-SPF")]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "Price Drops" in titles
        assert digest.summary.price_drops == 2

    def test_price_increases_section(self) -> None:
        events = [_event(EventType.PRICE_INCREASE)]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "Price Increases" in titles
        assert digest.summary.price_increases == 1

    def test_stock_changes_counted(self) -> None:
        events = [
            _event(EventType.OUT_OF_STOCK),
            _event(EventType.BACK_IN_STOCK),
        ]
        digest = self.builder.build(_run(), events)
        assert digest.summary.stock_changes == 2

    def test_new_products_section(self) -> None:
        events = [_event(EventType.NEW_PRODUCT)]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "New Products" in titles
        assert digest.summary.new_products == 1

    def test_removed_products_section(self) -> None:
        events = [_event(EventType.REMOVED_PRODUCT)]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "Removed Products" in titles
        assert digest.summary.removed_products == 1

    def test_marketplace_price_gap_section(self) -> None:
        events = [_event(EventType.MARKETPLACE_PRICE_GAP)]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "Marketplace Price Gaps" in titles

    def test_empty_sections_not_included(self) -> None:
        events = [_event(EventType.PRICE_DROP)]
        digest = self.builder.build(_run(), events)
        titles = [s.title for s in digest.sections]
        assert "Price Increases" not in titles
        assert "New Products" not in titles

    def test_top_discounts_sorted(self) -> None:
        events = [
            _event(EventType.PRICE_DROP, old_value="1000", new_value="800"),
            _event(EventType.PRICE_DROP, old_value="1000", new_value="500", sku="DT-B"),
            _event(EventType.PRICE_DROP, old_value="1000", new_value="900", sku="DT-C"),
        ]
        digest = self.builder.build(_run(), events)
        discount_section = next(s for s in digest.sections if s.title == "Top Discounts")
        assert discount_section.events[0]["new_value"] == "500"
        assert discount_section.events[-1]["new_value"] == "900"

    def test_top_discounts_limited_to_10(self) -> None:
        events = [_event(EventType.PRICE_DROP, sku=f"SKU{i}") for i in range(15)]
        digest = self.builder.build(_run(), events)
        discount_section = next(s for s in digest.sections if s.title == "Top Discounts")
        assert len(discount_section.events) == 10

    def test_dashboard_link(self) -> None:
        digest = self.builder.build(_run(), [], dashboard_url="https://sheets.google.com/d/abc")
        assert digest.dashboard is not None
        assert digest.dashboard.url == "https://sheets.google.com/d/abc"

    def test_no_dashboard_when_none(self) -> None:
        digest = self.builder.build(_run(), [], dashboard_url=None)
        assert digest.dashboard is None

    def test_run_metadata(self) -> None:
        run = _run(id=7, duration_ms=90_000)
        digest = self.builder.build(run, [])
        assert digest.run_id == 7
        assert digest.run_duration == "1m 30s"
        assert digest.claude_model == "claude-sonnet-4-20250514"
        assert digest.git_commit == "abc123def456"
        assert digest.app_version == "1.0.0"

    def test_summary_totals(self) -> None:
        run = _run(normalized_products=100, marketplaces_processed=3)
        events = [_event(EventType.PRICE_DROP) for _ in range(5)]
        digest = self.builder.build(run, events)
        assert digest.summary.total_products == 100
        assert digest.summary.total_marketplaces == 3
        assert digest.summary.total_events == 5

    def test_format_duration_seconds(self) -> None:
        assert EmailBuilder._format_duration(45_000) == "45s"

    def test_format_duration_minutes(self) -> None:
        assert EmailBuilder._format_duration(150_000) == "2m 30s"

    def test_format_duration_hours(self) -> None:
        assert EmailBuilder._format_duration(3_720_000) == "1h 2m"

    def test_format_duration_none(self) -> None:
        assert EmailBuilder._format_duration(None) == "N/A"

    def test_format_timestamp_none(self) -> None:
        assert EmailBuilder._format_timestamp(None) == "N/A"
