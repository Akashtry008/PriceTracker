"""Flipkart Minutes product page scraper — stub for future implementation.

To implement, add:
- Navigation to product pages
- Parser delegation to FlipkartMinutesProductParser
- Error handling and fallback snapshots
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Page

from config.settings import Settings
from src.marketplace.base_scraper import BaseMarketplaceScraper
from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot


class FlipkartMinutesScraper(BaseMarketplaceScraper):
    """Flipkart Minutes scraper — not yet implemented.

    Raises:
        NotImplementedError: Always, until implementation is added.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        self._page = page
        self._settings = settings

    def scrape(self, products: list[Product]) -> list[ProductSnapshot]:
        raise NotImplementedError(
            "Flipkart Minutes scraper not yet implemented. "
            "Add navigation, parser delegation, and error handling."
        )
