"""Flipkart Minutes product discovery engine — stub for future implementation.

Flipkart Minutes is Flipkart's quick-commerce arm.
Discovery may share infrastructure with Flipkart but target different URLs.

To implement, add:
- Minutes-specific search/browse URL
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


class FlipkartMinutesDiscoveryEngine(BaseDiscoveryEngine):
    """Flipkart Minutes discovery engine — not yet implemented.

    Raises:
        NotImplementedError: Always, until implementation is added.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        self._page = page
        self._settings = settings

    @property
    def marketplace_name(self) -> str:
        return "FlipkartMinutes"

    def discover(self) -> list[Product]:
        raise NotImplementedError(
            "Flipkart Minutes discovery not yet implemented. "
            "May share infrastructure with Flipkart but target "
            "different URL patterns for quick-commerce listings."
        )
