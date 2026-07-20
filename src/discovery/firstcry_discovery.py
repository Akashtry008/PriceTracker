"""FirstCry product discovery engine — stub for future implementation.

To implement, add:
- Search URL construction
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


class FirstCryDiscoveryEngine(BaseDiscoveryEngine):
    """FirstCry discovery engine — not yet implemented.

    Raises:
        NotImplementedError: Always, until implementation is added.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        self._page = page
        self._settings = settings

    @property
    def marketplace_name(self) -> str:
        return "FirstCry"

    def discover(self) -> list[Product]:
        raise NotImplementedError(
            "FirstCry discovery not yet implemented. "
            "Add search URL, card selectors, and pagination logic."
        )
