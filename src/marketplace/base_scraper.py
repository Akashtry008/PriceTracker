"""Abstract base class for marketplace product page scrapers.

Every marketplace scraper (Amazon, Flipkart, etc.) extends this class
and implements ``scrape()``. The interface guarantees that all scrapers
accept ``list[Product]`` and return ``list[ProductSnapshot]``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot


class BaseMarketplaceScraper(ABC):
    """Contract for marketplace product page scrapers.

    Subclasses must implement:
        - ``scrape(products)``: navigate → parse → ``list[ProductSnapshot]``

    The scraper owns browser navigation and error recovery. All DOM
    extraction is delegated to a marketplace-specific parser class.
    """

    @abstractmethod
    def scrape(self, products: list[Product]) -> list[ProductSnapshot]:
        """Scrape price and stock data for every product in the catalog.

        Args:
            products: Discovery catalog to scrape.

        Returns:
            List of ``ProductSnapshot`` records, one per input product.
            Products that fail to scrape produce fallback snapshots with
            ``None`` price fields and ``UNKNOWN`` stock status.
        """
