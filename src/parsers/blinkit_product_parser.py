"""Blinkit product page parser — stub for future implementation.

Blinkit is a quick-commerce (10-minute delivery) platform.
Product pages are SPA-based and may require waiting for JS hydration.

To implement this parser, add CSS selectors for:
- Price display elements
- MRP / strikethrough price elements
- Out-of-stock indicators
- JSON-LD Product schema extraction

Note: Blinkit catalogs are category-based, not search-based.
Discovery may need a different approach than traditional search.
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Page

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.utils.price_parser import compute_discount as _compute_discount
from src.utils.price_parser import parse_price_string as _parse_price_string


class BlinkitProductParser:
    """Blinkit product page parser — not yet implemented.

    Raises:
        NotImplementedError: Always, until selectors are added.
    """

    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        """Parse a loaded Blinkit product page.

        Raises:
            NotImplementedError: Always.
        """
        raise NotImplementedError(
            "Blinkit parser not yet implemented. "
            "Add CSS selectors for price and stock indicators. "
            "Note: Blinkit is quick-commerce; catalog approach may differ."
        )
