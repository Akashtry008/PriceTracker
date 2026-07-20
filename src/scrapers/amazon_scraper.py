"""Amazon India product page scraper — orchestrates navigation and parsing.

The scraper owns browser navigation, error recovery, and retry logic.
All DOM extraction is delegated to ``AmazonProductParser``.
"""

from __future__ import annotations

from loguru import logger
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from tqdm import tqdm

from config.settings import Settings
from src.marketplace.base_scraper import BaseMarketplaceScraper
from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot
from src.parsers.amazon_product_parser import AmazonProductParser
from src.utils.navigation import navigate_with_retry

CAPTCHA_SELECTOR = 'form[action*="validateCaptcha"]'


class AmazonScraper(BaseMarketplaceScraper):
    """Scrapes price and stock data from Amazon India product pages.

    Lifecycle:
        1. Caller provides an active ``Page`` from ``BrowserManager``.
        2. ``scrape()`` iterates over products sequentially.
        3. Each product is navigated to, parsed, and collected.
        4. Navigation failures are retried; parsing failures are not.

    The scraper never references CSS selectors — all DOM knowledge
    lives inside ``AmazonProductParser``.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        """Initialize the scraper.

        Args:
            page: Active Playwright page from ``BrowserManager``.
            settings: Application configuration for timeouts and retries.
        """
        self._page = page
        self._settings = settings
        self._parser = AmazonProductParser()

    def scrape(self, products: list[Product]) -> list[ProductSnapshot]:
        """Scrape price and stock data for every product in the catalog.

        Args:
            products: Discovery catalog returned by ``AmazonDiscoveryEngine``.

        Returns:
            List of ``ProductSnapshot`` records, one per input product.
            Products that fail to scrape produce fallback snapshots with
            ``None`` price fields and ``UNKNOWN`` stock status.
        """
        if not products:
            logger.warning("No products to scrape.")
            return []

        logger.info("Loading {} products...", len(products))

        snapshots: list[ProductSnapshot] = []
        total = len(products)

        with tqdm(total=total, desc="Scraping", unit="product") as progress:
            for index, product in enumerate(products, start=1):
                logger.info("[{}/{}] Opening {}", index, total, product.name)
                snapshot = self._scrape_single(product, index, total)
                snapshots.append(snapshot)

                if snapshot.selling_price is not None:
                    logger.info("  Price: ₹{}", snapshot.selling_price)
                else:
                    logger.info("  Price: N/A")

                if snapshot.mrp is not None:
                    logger.info("  MRP: ₹{}", snapshot.mrp)

                if snapshot.discount_percent is not None:
                    logger.info("  Discount: {}%", snapshot.discount_percent)

                logger.info("  Stock: {}", snapshot.stock_status.value)
                progress.update(1)

        logger.info("Finished. {}/{} products scraped successfully.", self._count_successes(snapshots), total)
        return snapshots

    def _scrape_single(
        self, product: Product, index: int, total: int
    ) -> ProductSnapshot:
        """Navigate to a product page and parse it into a snapshot.

        Navigation failures are retried via tenacity. Parsing failures
        and any other exceptions produce a fallback snapshot.
        """
        try:
            self._navigate_with_retry(product.url)
            self._handle_blockers()

            snapshot = self._parser.parse(self._page, product)
            logger.debug("Snapshot saved for {} ({})", product.name, product.product_id)
            return snapshot

        except (PlaywrightTimeoutError, PlaywrightError, OSError) as exc:
            logger.error(
                "[{}/{}] Navigation failed for {}: {}",
                index,
                total,
                product.product_id,
                exc,
            )
            return ProductSnapshot.from_product_with_defaults(
                marketplace=product.marketplace,
                product_id=product.product_id,
                product_name=product.name,
                product_url=product.url,
            )

        except ValueError as exc:
            logger.error(
                "[{}/{}] Parse guard triggered for {}: {}",
                index,
                total,
                product.product_id,
                exc,
            )
            return ProductSnapshot.from_product_with_defaults(
                marketplace=product.marketplace,
                product_id=product.product_id,
                product_name=product.name,
                product_url=product.url,
            )

        except Exception as exc:
            logger.error(
                "[{}/{}] Unexpected error for {}: {}",
                index,
                total,
                product.product_id,
                exc,
            )
            return ProductSnapshot.from_product_with_defaults(
                marketplace=product.marketplace,
                product_id=product.product_id,
                product_name=product.name,
                product_url=product.url,
            )

    def _navigate_with_retry(self, url: str) -> None:
        """Navigate to a URL with tenacity-backed retries on transient failures."""
        navigate_with_retry(self._page, url, self._settings)

    def _handle_blockers(self) -> None:
        """Detect captcha pages and raise to trigger fallback snapshot."""
        if self._page.locator(CAPTCHA_SELECTOR).count() > 0:
            logger.warning("Captcha detected — will create fallback snapshot.")
            raise ValueError("Amazon captcha detected during scraping.")

    @staticmethod
    def _count_successes(snapshots: list[ProductSnapshot]) -> int:
        """Count snapshots that have at least a selling price."""
        return sum(1 for s in snapshots if s.selling_price is not None)
