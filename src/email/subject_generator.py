"""Generate concise, informative email subject lines.

SubjectGenerator receives an EmailSummary and brand name, then
produces a subject string that accurately reflects the digest
content. Contains zero side-effects — pure transformation.
"""

from __future__ import annotations

from src.email.email_models import EmailSummary


class SubjectGenerator:
    """Builds email subject lines from digest summary data.

    Args:
        brand_name: Configured brand name (e.g. "Dermatouch").
    """

    def __init__(self, brand_name: str) -> None:
        self._brand = brand_name

    def generate(self, summary: EmailSummary) -> str:
        """Return a subject line reflecting the digest contents.

        The subject is structured as:
        ``<Brand> Price Tracker | <highlights>``

        When no events exist, a static "no changes" message is used.

        Args:
            summary: Aggregate counts from the current pipeline run.

        Returns:
            A single-line subject string (max ~80 chars).
        """
        if summary.total_events == 0:
            return f"{self._brand} Tracker | No Changes Detected"

        parts: list[str] = []

        if summary.price_drops > 0:
            parts.append(f"{summary.price_drops} Price Drop{'s' if summary.price_drops != 1 else ''}")

        if summary.price_increases > 0:
            parts.append(
                f"{summary.price_increases} Price Increase{'s' if summary.price_increases != 1 else ''}"
            )

        stock_total = summary.stock_changes
        if stock_total > 0:
            parts.append(
                f"{stock_total} Stock Change{'s' if stock_total != 1 else ''}"
            )

        if summary.new_products > 0:
            parts.append(
                f"{summary.new_products} New Product{'s' if summary.new_products != 1 else ''}"
            )

        if summary.removed_products > 0:
            parts.append(
                f"{summary.removed_products} Removed"
            )

        if not parts:
            parts.append(f"{summary.total_events} Change{'s' if summary.total_events != 1 else ''}")

        highlights = " | ".join(parts)
        return f"{self._brand} Price Tracker | {highlights}"
