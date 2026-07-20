"""Flipkart Minutes product page parser — stub for future implementation.

Flipkart Minutes is Flipkart's quick-commerce (10-minute delivery) arm.
Product pages may share infrastructure with Flipkart but have different
layout and availability patterns.

To implement this parser, add CSS selectors for:
- Price display elements
- MRP / strikethrough price elements
- Out-of-stock / delivery-time indicators
- JSON-LD Product schema extraction

Note: Flipkart Minutes may require a different URL pattern
(e.g., flipkart.com/minutes/... vs flipkart.com/...).
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Page

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.utils.price_parser import compute_discount as _compute_discount
from src.utils.price_parser import parse_price_string as _parse_price_string


class FlipkartMinutesProductParser:
    """Flipkart Minutes product page parser — not yet implemented.

    Raises:
        NotImplementedError: Always, until selectors are added.
    """

    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        """Parse a loaded Flipkart Minutes product page.

        Raises:
            NotImplementedError: Always.
        """
        raise NotImplementedError(
            "Flipkart Minutes parser not yet implemented. "
            "Add CSS selectors for price and stock indicators. "
            "Note: Flipkart Minutes is quick-commerce; may share "
            "infrastructure with Flipkart but different layout."
        )
