"""JioMart product page parser — stub for future implementation.

To implement this parser, add CSS selectors for:
- Price display elements
- MRP / strikethrough price elements
- Add-to-cart / out-of-stock indicators
- JSON-LD Product schema extraction

JioMart uses a standard e-commerce layout with Reliance Digital styling.
Product pages include JSON-LD structured data.
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Page

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.utils.price_parser import compute_discount as _compute_discount
from src.utils.price_parser import parse_price_string as _parse_price_string


class JioMartProductParser:
    """JioMart product page parser — not yet implemented.

    Raises:
        NotImplementedError: Always, until selectors are added.
    """

    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        """Parse a loaded JioMart product page.

        Raises:
            NotImplementedError: Always.
        """
        raise NotImplementedError(
            "JioMart parser not yet implemented. "
            "Add CSS selectors for price, MRP, and stock indicators."
        )
