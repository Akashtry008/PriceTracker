"""Zepto product discovery engine — stub for future implementation.

Zepto is quick-commerce — catalogs are category-based, not search-based.
Discovery may need to traverse category pages rather than search results.

To implement, add:
- Category/subcategory traversal or search URL
- Product card extraction selectors
- Pagination handling
- Product ID extraction from URLs
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Page

from config.settings import Settings
from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.models.product import Product


class ZeptoDiscoveryEngine(BaseDiscoveryEngine):
    """Zepto discovery engine — not yet implemented.

    Raises:
        NotImplementedError: Always, until implementation is added.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        self._page = page
        self._settings = settings

    @property
    def marketplace_name(self) -> str:
        return "Zepto"

    def discover(self) -> list[Product]:
        raise NotImplementedError(
            "Zepto discovery not yet implemented. "
            "Note: Zepto is quick-commerce; catalog approach may differ "
            "from traditional search-based discovery."
        )
