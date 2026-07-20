"""Presentation-layer email models.

These models represent the structure of an email digest. They are
independent of SMTP, templates, and change detection logic. Their
sole responsibility is to carry data between the email builder
and the HTML renderer.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EmailSection:
    """A single section inside the email digest (e.g. Price Drops).

    Attributes:
        title: Human-readable section heading.
        icon: Single emoji or character prefix for visual scanning.
        events: Ordered list of event dicts with keys matching
            the Jinja2 template expectations (``sku``, ``product``,
            ``old_value``, ``new_value``, ``marketplace``,
            ``severity``).
    """

    title: str
    icon: str
    events: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class EmailSummary:
    """Aggregate numbers displayed as summary cards.

    Attributes:
        total_products: Number of products in the current run.
        total_marketplaces: Number of marketplaces processed.
        total_events: Total change events detected.
        price_drops: Count of PRICE_DROP events.
        price_increases: Count of PRICE_INCREASE events.
        stock_changes: Count of OUT_OF_STOCK + BACK_IN_STOCK events.
        new_products: Count of NEW_PRODUCT events.
        removed_products: Count of REMOVED_PRODUCT events.
    """

    total_products: int = 0
    total_marketplaces: int = 0
    total_events: int = 0
    price_drops: int = 0
    price_increases: int = 0
    stock_changes: int = 0
    new_products: int = 0
    removed_products: int = 0


@dataclass(frozen=True)
class DashboardLink:
    """Google Sheets dashboard reference for the email CTA.

    Attributes:
        url: Full Google Sheets URL.
        label: Button text (default: "Open Google Dashboard").
    """

    url: str
    label: str = "Open Google Dashboard"


@dataclass(frozen=True)
class EmailDigest:
    """Top-level structure passed to the HTML renderer.

    Attributes:
        brand_name: Configured brand name (e.g. "Dermatouch").
        subject: Generated email subject line.
        summary: Aggregate numbers for summary cards.
        sections: Ordered sections (only non-empty sections included).
        dashboard: Google Sheets link (may be ``None``).
        run_id: Current pipeline run ID.
        run_timestamp: Formatted UTC timestamp string.
        run_duration: Formatted duration string (e.g. "2m 34s").
        marketplaces_processed: Number of marketplaces.
        claude_model: Claude model used (or ``None``).
        app_version: Application version string.
        git_commit: Git commit hash (or ``None``).
    """

    brand_name: str
    subject: str
    summary: EmailSummary
    sections: list[EmailSection] = field(default_factory=list)
    dashboard: DashboardLink | None = None
    run_id: int | None = None
    run_timestamp: str = ""
    run_duration: str = ""
    marketplaces_processed: int = 0
    claude_model: str | None = None
    app_version: str | None = None
    git_commit: str | None = None
