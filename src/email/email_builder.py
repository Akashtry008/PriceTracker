"""Build an EmailDigest from pipeline run data and change events.

EmailBuilder is the single entry point for digest construction.
It groups ChangeEvents into sections, computes summary counts,
and delegates subject generation to SubjectGenerator. It performs
no SMTP, no rendering, and no file I/O.
"""

from __future__ import annotations

from datetime import datetime, timezone

from loguru import logger

from src.email.email_models import (
    DashboardLink,
    EmailDigest,
    EmailSection,
    EmailSummary,
)
from src.email.subject_generator import SubjectGenerator
from src.models.change_event import ChangeEvent, EventType
from src.models.pipeline_run import PipelineRun


class EmailBuilder:
    """Constructs EmailDigest instances from pipeline data.

    Args:
        brand_name: Configured brand name (e.g. "Dermatouch").
        app_version: Application version string (e.g. "1.0.0").
    """

    # Section ordering — index determines display order in the email.
    _SECTION_ORDER: list[tuple[str, str, EventType | None]] = [
        ("Price Drops", "\U0001f4b8", EventType.PRICE_DROP),
        ("Price Increases", "\U0001f4c8", EventType.PRICE_INCREASE),
        ("Back In Stock", "\u2705", EventType.BACK_IN_STOCK),
        ("Out Of Stock", "\u274c", EventType.OUT_OF_STOCK),
        ("Marketplace Price Gaps", "\U0001f4ca", EventType.MARKETPLACE_PRICE_GAP),
        ("New Products", "\u2b50", EventType.NEW_PRODUCT),
        ("Removed Products", "\U0001f6ab", EventType.REMOVED_PRODUCT),
        ("Top Discounts", "\U0001f3af", None),  # Computed separately
    ]

    def __init__(self, brand_name: str, app_version: str = "1.0.0") -> None:
        self._brand_name = brand_name
        self._app_version = app_version
        self._subject_gen = SubjectGenerator(brand_name)

    def build(
        self,
        current_run: PipelineRun,
        events: list[ChangeEvent],
        dashboard_url: str | None = None,
        previous_run: PipelineRun | None = None,
    ) -> EmailDigest:
        """Build an EmailDigest from pipeline run data.

        Args:
            current_run: The completed pipeline run.
            events: Change events detected in this run.
            dashboard_url: Optional Google Sheets dashboard URL.
            previous_run: Optional previous run for duration comparison.

        Returns:
            Fully populated EmailDigest.
        """
        logger.info("Building email digest for run {}...", current_run.id)

        summary = self._build_summary(current_run, events)
        sections = self._build_sections(events)
        subject = self._subject_gen.generate(summary)
        dashboard = DashboardLink(url=dashboard_url) if dashboard_url else None

        run_timestamp = self._format_timestamp(current_run.started_at)
        run_duration = self._format_duration(current_run.duration_ms)

        digest = EmailDigest(
            brand_name=self._brand_name,
            subject=subject,
            summary=summary,
            sections=sections,
            dashboard=dashboard,
            run_id=current_run.id,
            run_timestamp=run_timestamp,
            run_duration=run_duration,
            marketplaces_processed=current_run.marketplaces_processed,
            claude_model=current_run.claude_model,
            app_version=self._app_version,
            git_commit=current_run.git_commit,
        )

        logger.info(
            "Digest built: {} events in {} sections.",
            summary.total_events,
            len(sections),
        )
        return digest

    def _build_summary(
        self, run: PipelineRun, events: list[ChangeEvent]
    ) -> EmailSummary:
        """Compute aggregate counts for summary cards.

        Args:
            run: Current pipeline run.
            events: All change events.

        Returns:
            EmailSummary with computed counts.
        """
        return EmailSummary(
            total_products=run.normalized_products,
            total_marketplaces=run.marketplaces_processed,
            total_events=len(events),
            price_drops=sum(1 for e in events if e.event_type == EventType.PRICE_DROP),
            price_increases=sum(
                1 for e in events if e.event_type == EventType.PRICE_INCREASE
            ),
            stock_changes=sum(
                1
                for e in events
                if e.event_type in (EventType.OUT_OF_STOCK, EventType.BACK_IN_STOCK)
            ),
            new_products=sum(
                1 for e in events if e.event_type == EventType.NEW_PRODUCT
            ),
            removed_products=sum(
                1 for e in events if e.event_type == EventType.REMOVED_PRODUCT
            ),
        )

    def _build_sections(self, events: list[ChangeEvent]) -> list[EmailSection]:
        """Group events into named sections, ordered by priority.

        Only sections with at least one event are included. Events
        within each section are sorted by severity (CRITICAL first),
        then by creation time.

        Args:
            events: All change events.

        Returns:
            Ordered list of non-empty EmailSection instances.
        """
        severity_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}

        by_type: dict[str, list[ChangeEvent]] = {}
        for event in events:
            key = event.event_type.value
            by_type.setdefault(key, []).append(event)

        discount_events = sorted(
            [
                e
                for e in events
                if e.event_type == EventType.PRICE_DROP
                and e.old_value
                and e.new_value
            ],
            key=lambda e: self._discount_pct(e),
            reverse=True,
        )

        sections: list[EmailSection] = []
        for title, icon, event_type in self._SECTION_ORDER:
            if event_type is None and title == "Top Discounts":
                grouped = discount_events[:10]
            elif event_type is not None:
                grouped = by_type.get(event_type.value, [])
            else:
                continue

            if not grouped:
                continue

            if title == "Top Discounts":
                section_events = [self._event_to_dict(e) for e in grouped]
            else:
                sorted_events = sorted(
                    grouped,
                    key=lambda e: (severity_order.get(e.severity.value, 99), e.created_at),
                )
                section_events = [self._event_to_dict(e) for e in sorted_events]
            sections.append(EmailSection(title=title, icon=icon, events=section_events))

        return sections

    @staticmethod
    def _event_to_dict(event: ChangeEvent) -> dict[str, str]:
        """Convert a ChangeEvent to a template-friendly dict.

        Args:
            event: ChangeEvent domain model.

        Returns:
            Dict with keys matching Jinja2 template variables.
        """
        return {
            "sku": event.sku,
            "product": event.sku,
            "old_value": event.old_value or "N/A",
            "new_value": event.new_value or "N/A",
            "marketplace": event.marketplace or "All",
            "severity": event.severity.value,
            "event_type": event.event_type.value,
        }

    @staticmethod
    def _discount_pct(event: ChangeEvent) -> float:
        """Calculate discount percentage from old/new values.

        Args:
            event: A PRICE_DROP event with numeric old/new values.

        Returns:
            Discount percentage (0–100), or 0.0 on parse failure.
        """
        try:
            old = float(event.old_value)
            new = float(event.new_value)
            if old > 0:
                return ((old - new) / old) * 100
        except (TypeError, ValueError):
            pass
        return 0.0

    @staticmethod
    def _format_timestamp(dt: datetime | None) -> str:
        """Format a datetime to a human-readable string.

        Args:
            dt: UTC datetime.

        Returns:
            Formatted string like "18 Jul 2026, 14:30 UTC".
        """
        if dt is None:
            return "N/A"
        return dt.strftime("%d %b %Y, %H:%M UTC")

    @staticmethod
    def _format_duration(ms: float | None) -> str:
        """Format milliseconds to a human-readable duration.

        Args:
            ms: Duration in milliseconds.

        Returns:
            Formatted string like "2m 34s" or "45s".
        """
        if ms is None:
            return "N/A"
        total_seconds = int(ms / 1000)
        if total_seconds < 60:
            return f"{total_seconds}s"
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        if minutes < 60:
            return f"{minutes}m {seconds}s"
        hours = minutes // 60
        minutes = minutes % 60
        return f"{hours}h {minutes}m"
