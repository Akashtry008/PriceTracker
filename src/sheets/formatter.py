"""Formatting rules for Google Sheets dashboards.

Defines headers, column widths, and conditional formatting rules
for normalized products and change events tabs.
"""

from __future__ import annotations

from typing import Any


class SheetsFormatter:
    """Static formatting rules for Google Sheets dashboards.

    Provides header definitions, column widths, and conditional
    formatting requests for each worksheet tab.
    """

    # ── Normalized Products tab ──────────────────────────────────────

    PRODUCTS_HEADERS = [
        "SKU",
        "Product Name",
        "Brand",
        "Category",
        "Size",
        "Variant",
        "Amazon Price",
        "Flipkart Price",
        "Lowest Price",
        "Amazon Stock",
        "Flipkart Stock",
        "Confidence",
        "Normalized At",
    ]

    PRODUCTS_COLUMN_WIDTHS = {
        1: 180,   # SKU
        2: 320,   # Product Name
        3: 120,   # Brand
        4: 140,   # Category
        5: 80,    # Size
        6: 120,   # Variant
        7: 120,   # Amazon Price
        8: 120,   # Flipkart Price
        9: 120,   # Lowest Price
        10: 100,  # Amazon Stock
        11: 100,  # Flipkart Stock
        12: 80,   # Confidence
        13: 160,  # Normalized At
    }

    # ── Change Events tab ────────────────────────────────────────────

    EVENTS_HEADERS = [
        "Event ID",
        "Run ID",
        "SKU",
        "Event Type",
        "Old Value",
        "New Value",
        "Marketplace",
        "Severity",
        "Detected At",
    ]

    EVENTS_COLUMN_WIDTHS = {
        1: 160,   # Event ID
        2: 60,    # Run ID
        3: 160,   # SKU
        4: 180,   # Event Type
        5: 120,   # Old Value
        6: 120,   # New Value
        7: 120,   # Marketplace
        8: 100,   # Severity
        9: 160,   # Detected At
    }

    # ── Summary tab ──────────────────────────────────────────────────

    SUMMARY_HEADERS = [
        "Metric",
        "Value",
    ]

    @staticmethod
    def header_format() -> dict[str, Any]:
        """Return gspread format dict for header row styling.

        Returns:
            Format dict for bold white text on dark background.
        """
        return {
            "backgroundColor": {"red": 0.2, "green": 0.2, "blue": 0.2},
            "textFormat": {
                "bold": True,
                "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                "fontSize": 11,
            },
            "horizontalAlignment": "CENTER",
        }

    @staticmethod
    def in_stock_format() -> dict[str, Any]:
        """Return format for IN_STOCK cells (green background)."""
        return {
            "backgroundColor": {"red": 0.85, "green": 0.95, "blue": 0.85},
            "textFormat": {
                "foregroundColor": {"red": 0.1, "green": 0.5, "blue": 0.1},
            },
        }

    @staticmethod
    def out_of_stock_format() -> dict[str, Any]:
        """Return format for OUT_OF_STOCK cells (red background)."""
        return {
            "backgroundColor": {"red": 0.95, "green": 0.85, "blue": 0.85},
            "textFormat": {
                "foregroundColor": {"red": 0.7, "green": 0.1, "blue": 0.1},
            },
        }

    @staticmethod
    def severity_format(severity: str) -> dict[str, Any]:
        """Return format dict for a given severity level.

        Args:
            severity: Severity string ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL').

        Returns:
            Format dict with appropriate background color.
        """
        colors = {
            "LOW": {"red": 0.9, "green": 0.95, "blue": 1.0},
            "MEDIUM": {"red": 1.0, "green": 0.95, "blue": 0.8},
            "HIGH": {"red": 1.0, "green": 0.85, "blue": 0.7},
            "CRITICAL": {"red": 0.95, "green": 0.75, "blue": 0.75},
        }
        bg = colors.get(severity, {"red": 1.0, "green": 1.0, "blue": 1.0})
        return {"backgroundColor": bg}

    @staticmethod
    def price_drop_format() -> dict[str, Any]:
        """Return format for price drop cells (green text)."""
        return {
            "textFormat": {
                "foregroundColor": {"red": 0.1, "green": 0.6, "blue": 0.1},
                "bold": True,
            }
        }

    @staticmethod
    def price_increase_format() -> dict[str, Any]:
        """Return format for price increase cells (red text)."""
        return {
            "textFormat": {
                "foregroundColor": {"red": 0.7, "green": 0.1, "blue": 0.1},
                "bold": True,
            }
        }

    @classmethod
    def build_product_row(
        cls,
        product: object,
        amazon_price: float | None = None,
        flipkart_price: float | None = None,
        amazon_stock: str = "N/A",
        flipkart_stock: str = "N/A",
    ) -> list[str]:
        """Build a row list for a normalized product.

        Args:
            product: NormalizedProduct domain model.
            amazon_price: Price on Amazon (or None).
            flipkart_price: Price on Flipkart (or None).
            amazon_stock: Stock status on Amazon.
            flipkart_stock: Stock status on Flipkart.

        Returns:
            List of string values for the row.
        """
        prices = [p for p in [amazon_price, flipkart_price] if p is not None]
        lowest = min(prices) if prices else None

        return [
            product.sku,
            product.canonical_name,
            product.brand,
            product.category or "",
            product.size or "",
            product.variant or "",
            f"{amazon_price:.0f}" if amazon_price else "N/A",
            f"{flipkart_price:.0f}" if flipkart_price else "N/A",
            f"{lowest:.0f}" if lowest else "N/A",
            amazon_stock,
            flipkart_stock,
            f"{product.confidence:.0%}",
            product.normalized_at.strftime("%Y-%m-%d %H:%M"),
        ]

    @classmethod
    def build_event_row(cls, event: object) -> list[str]:
        """Build a row list for a change event.

        Args:
            event: ChangeEvent domain model.

        Returns:
            List of string values for the row.
        """
        return [
            event.event_id,
            str(event.run_id),
            event.sku,
            event.event_type.value,
            event.old_value or "",
            event.new_value or "",
            event.marketplace or "All",
            event.severity.value,
            event.created_at.strftime("%Y-%m-%d %H:%M"),
        ]
