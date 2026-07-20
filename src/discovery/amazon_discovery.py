"""Amazon India product discovery engine."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urljoin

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
from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.models.product import Product
from src.utils.navigation import navigate_with_retry

MARKETPLACE_NAME = "Amazon"
SEARCH_RESULT_SELECTOR = 'div[data-component-type="s-search-result"]'
NEXT_PAGE_SELECTOR = "a.s-pagination-next:not(.s-pagination-disabled)"
NO_RESULTS_SELECTOR = '[data-component-type="s-no-results"]'
CAPTCHA_SELECTOR = 'form[action*="validateCaptcha"]'
ASIN_PATTERN = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})")
SPONSORED_PREFIX = "Sponsored Ad - "


class AmazonDiscoveryEngine(BaseDiscoveryEngine):
    """Discovers brand products on Amazon India via search and pagination.

    Returns normalized ``Product`` instances suitable for the shared
    multi-marketplace pipeline. Does not scrape prices.
    """

    def __init__(self, page: Page, settings: Settings) -> None:
        """Initialize the discovery engine.

        Args:
            page: Active Playwright page from ``BrowserManager``.
            settings: Application configuration (brand, limits, retries).
        """
        self._page = page
        self._settings = settings

    @property
    def marketplace_name(self) -> str:
        """Return the canonical marketplace name."""
        return MARKETPLACE_NAME

    def discover(self) -> list[Product]:
        """Run full Amazon discovery for the configured brand.

        Returns:
            Deduplicated-by-collection list of ``Product`` records. Final
            deduplication is performed by ``ProductFileHandler`` before save.
        """
        logger.info("Searching Amazon India for brand: {}", self._settings.brand_name)
        self._warm_up_session()
        self._navigate_to_search()

        all_products: list[Product] = []
        page_number = 1

        with tqdm(total=self._settings.max_pages, desc="Amazon pages", unit="page") as progress:
            while page_number <= self._settings.max_pages:
                logger.info("Found Page {}", page_number)
                page_products = self._extract_current_page_products()
                all_products.extend(page_products)
                logger.info(
                    "Collected {} products ({} on this page)",
                    len(all_products),
                    len(page_products),
                )
                progress.update(1)
                progress.set_postfix(total_products=len(all_products))

                if page_number >= self._settings.max_pages:
                    logger.info(
                        "Reached MAX_PAGES limit ({})",
                        self._settings.max_pages,
                    )
                    break

                if not self._go_to_next_page():
                    logger.info("No next page available. Stopping pagination.")
                    break

                page_number += 1
                logger.info("Moving to Page {}", page_number)

        logger.info("Finished Amazon discovery. Total raw products: {}", len(all_products))
        return all_products

    def _warm_up_session(self) -> None:
        """Visit Amazon homepage first to establish cookies and locale context."""
        homepage = self._settings.amazon_base_url.rstrip("/")
        logger.debug("Warming up session at {}", homepage)
        self._goto_with_retry(homepage)
        self._page.wait_for_timeout(1_500)

    def _navigate_to_search(self) -> None:
        """Open the brand search results page with retry on transient failures."""
        url = self._settings.amazon_search_url
        logger.debug("Navigating to search URL: {}", url)
        self._goto_with_retry(url)
        self._handle_blockers()
        self._page.wait_for_selector(
            f"{SEARCH_RESULT_SELECTOR}, {NO_RESULTS_SELECTOR}",
            timeout=self._settings.timeout_ms,
        )

    def _goto_with_retry(self, url: str) -> None:
        """Navigate to a URL with tenacity-backed retries."""
        navigate_with_retry(self._page, url, self._settings)

    def _handle_blockers(self) -> None:
        """Detect captcha or zero-result pages and log actionable messages."""
        if self._page.locator(CAPTCHA_SELECTOR).count() > 0:
            logger.error(
                "Amazon captcha detected. Try HEADLESS=False or retry later."
            )
            raise RuntimeError("Amazon captcha blocked the search request.")

        if self._page.locator(NO_RESULTS_SELECTOR).count() > 0:
            logger.warning(
                "Amazon returned no results for brand: {}",
                self._settings.brand_name,
            )

    def _extract_current_page_products(self) -> list[Product]:
        """Parse all product cards on the current search results page."""
        self._page.wait_for_selector(
            SEARCH_RESULT_SELECTOR,
            timeout=self._settings.timeout_ms,
        )
        cards = self._page.locator(SEARCH_RESULT_SELECTOR)
        count = cards.count()
        products: list[Product] = []

        for index in range(count):
            card = cards.nth(index)
            product = self._parse_product_card(card)
            if product is not None:
                products.append(product)

        return products

    def _parse_product_card(self, card) -> Product | None:
        """Extract a single ``Product`` from a search result card locator."""
        asin = (card.get_attribute("data-asin") or "").strip()
        if not asin:
            return None

        name = self._extract_product_name(card)
        if not name:
            logger.debug("Skipping ASIN {} — missing product name", asin)
            return None

        relative_url = self._extract_product_url(card)
        product_url = self._build_product_url(relative_url, asin)
        image_url = self._extract_image_url(card)

        return Product(
            marketplace=MARKETPLACE_NAME,
            product_id=asin,
            name=name,
            url=product_url,
            image_url=image_url,
            discovered_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _extract_product_name(card) -> str:
        """Read the full product title from a result card.

        Amazon India often exposes the complete title via ``img[alt]`` or
        ``a[aria-label]`` rather than visible ``h2`` text.
        """
        image_locator = card.locator("img.s-image")
        if image_locator.count() > 0:
            alt_text = (image_locator.first.get_attribute("alt") or "").strip()
            if alt_text:
                return AmazonDiscoveryEngine._clean_product_name(alt_text)

        link_locator = card.locator("h2 a")
        if link_locator.count() > 0:
            aria_label = (link_locator.first.get_attribute("aria-label") or "").strip()
            if aria_label:
                return AmazonDiscoveryEngine._clean_product_name(aria_label)
            link_text = (link_locator.first.inner_text() or "").strip()
            if link_text:
                return AmazonDiscoveryEngine._clean_product_name(link_text)

        heading_locator = card.locator("h2")
        if heading_locator.count() > 0:
            return AmazonDiscoveryEngine._clean_product_name(
                (heading_locator.first.inner_text() or "").strip()
            )

        return ""

    @staticmethod
    def _clean_product_name(name: str) -> str:
        """Normalize raw listing titles from Amazon search cards."""
        cleaned = name.strip()
        if cleaned.startswith(SPONSORED_PREFIX):
            cleaned = cleaned[len(SPONSORED_PREFIX) :].strip()
        return cleaned

    @staticmethod
    def _extract_product_url(card) -> str:
        """Read the relative product link from a result card."""
        link_locator = card.locator("h2 a").first
        if link_locator.count() == 0:
            return ""
        return (link_locator.get_attribute("href") or "").strip()

    @staticmethod
    def _extract_image_url(card) -> str | None:
        """Read the primary image URL from a result card."""
        image_locator = card.locator("img.s-image").first
        if image_locator.count() == 0:
            return None
        src = (image_locator.get_attribute("src") or "").strip()
        return src or None

    def _build_product_url(self, relative_url: str, asin: str) -> str:
        """Build a canonical Amazon India product URL."""
        base = self._settings.amazon_base_url.rstrip("/")

        if relative_url:
            absolute = urljoin(base + "/", relative_url)
            match = ASIN_PATTERN.search(absolute)
            if match:
                return f"{base}/dp/{match.group(1)}"
            if asin:
                return f"{base}/dp/{asin}"
            return absolute

        return f"{base}/dp/{asin}"

    def _go_to_next_page(self) -> bool:
        """Navigate to the next search results page if available."""
        next_button = self._page.locator(NEXT_PAGE_SELECTOR)
        if next_button.count() == 0:
            return False

        next_href = next_button.first.get_attribute("href")
        if not next_href:
            return False

        next_url = urljoin(self._settings.amazon_base_url.rstrip("/") + "/", next_href)
        logger.debug("Navigating to next page: {}", next_url)

        try:
            self._goto_with_retry(next_url)
            self._handle_blockers()
            return True
        except Exception as exc:
            logger.error("Failed to load next page: {}", exc)
            return False
