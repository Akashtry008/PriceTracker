"""Myntra India product discovery engine."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urljoin

from loguru import logger
from playwright.sync_api import Page
from tqdm import tqdm

from config.settings import Settings
from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.models.product import Product
from src.utils.navigation import navigate_with_retry

MARKETPLACE_NAME = "Myntra"

# ---------------------------------------------------------------------------
# Myntra DOM selectors
# ---------------------------------------------------------------------------

PRODUCT_CARD_SELECTOR = "li.product-base"
PRODUCT_LINK_SELECTOR = "a[href*='/buy']"
PRODUCT_TITLE_SELECTOR = "h3.product-brand, h4.product-product"
PRODUCT_IMAGE_SELECTOR = "img.img-responsive, img[class*='product-image']"

MYNTRA_PRODUCT_ID_PATTERN = re.compile(r"/(\d+)/buy")
NEXT_PAGE_SELECTOR = "a.pagination-next, a[aria-label='next'], li.pagination-next a"
NO_RESULTS_SELECTOR = "div.search-searchNoResults, div.no-results"


class MyntraDiscoveryEngine(BaseDiscoveryEngine):
    """Discovers brand products on Myntra India via search and pagination.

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
        """Run full Myntra discovery for the configured brand.

        Returns:
            List of ``Product`` records discovered across all result pages.
        """
        logger.info("Searching Myntra India for brand: {}", self._settings.brand_name)
        self._warm_up_session()
        self._navigate_to_search()

        all_products: list[Product] = []
        page_number = 1

        with tqdm(
            total=self._settings.max_pages, desc="Myntra pages", unit="page"
        ) as progress:
            while page_number <= self._settings.max_pages:
                logger.info("Myntra Page {}", page_number)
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
                        "Reached MAX_PAGES limit ({})", self._settings.max_pages
                    )
                    break

                if not self._go_to_next_page():
                    logger.info("No next page available. Stopping pagination.")
                    break

                page_number += 1
                logger.info("Moving to Myntra Page {}", page_number)

        logger.info(
            "Finished Myntra discovery. Total raw products: {}", len(all_products)
        )
        return all_products

    def _warm_up_session(self) -> None:
        """Visit Myntra homepage to establish cookies and locale context."""
        homepage = self._settings.myntra_base_url.rstrip("/")
        logger.debug("Warming up Myntra session at {}", homepage)
        navigate_with_retry(self._page, homepage, self._settings, wait_until="domcontentloaded")
        self._page.wait_for_timeout(1_500)

    def _navigate_to_search(self) -> None:
        """Open the brand search results page."""
        url = self._settings.myntra_search_url
        logger.debug("Navigating to Myntra search URL: {}", url)
        navigate_with_retry(self._page, url, self._settings, wait_until="domcontentloaded")
        self._page.wait_for_timeout(1_000)

    def _extract_current_page_products(self) -> list[Product]:
        """Parse all product cards on the current search results page."""
        self._page.wait_for_timeout(2_000)

        cards = self._page.locator(PRODUCT_CARD_SELECTOR)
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
        product_id = self._extract_product_id(card)
        name = self._extract_product_name(card)
        product_url = self._extract_product_url(card)
        image_url = self._extract_image_url(card)

        if not name:
            logger.debug("Myntra: Skipping card — missing product name")
            return None

        if not product_url:
            logger.debug("Myntra: Skipping {} — missing product URL", name)
            return None

        if not product_id:
            logger.debug("Myntra: Skipping {} — could not extract product ID", name)
            return None

        return Product(
            marketplace=MARKETPLACE_NAME,
            product_id=str(product_id),
            name=name,
            url=product_url,
            image_url=image_url,
            discovered_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _extract_product_name(card) -> str:
        """Read the product title from a Myntra result card."""
        for selector in PRODUCT_TITLE_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                text = (locator.first.inner_text() or "").strip()
                if text:
                    return text

        img_locator = card.locator("img")
        if img_locator.count() > 0:
            alt = (img_locator.first.get_attribute("alt") or "").strip()
            if alt:
                return alt

        return ""

    @staticmethod
    def _extract_product_url(card) -> str:
        """Read the product link from a Myntra result card."""
        for selector in PRODUCT_LINK_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                href = (locator.first.get_attribute("href") or "").strip()
                if href:
                    if href.startswith("http"):
                        return href
                    return "https://www.myntra.com/" + href.lstrip("/")
        return ""

    @staticmethod
    def _extract_image_url(card) -> str | None:
        """Read the primary image URL from a result card."""
        for selector in PRODUCT_IMAGE_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                src = (locator.first.get_attribute("src") or "").strip()
                if src:
                    return src

        img_locator = card.locator("img")
        if img_locator.count() > 0:
            src = (img_locator.first.get_attribute("src") or "").strip()
            if src:
                return src

        return None

    @staticmethod
    def _extract_product_id(card) -> str | None:
        """Extract the Myntra product ID from a product card.

        Myntra product IDs are numeric and found in the URL as ``?p={ID}``.
        """
        for selector in PRODUCT_LINK_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                href = (locator.first.get_attribute("href") or "").strip()
                match = MYNTRA_PRODUCT_ID_PATTERN.search(href)
                if match:
                    return match.group(1)

        all_links = card.locator("a")
        for i in range(all_links.count()):
            href = (all_links.nth(i).get_attribute("href") or "").strip()
            match = MYNTRA_PRODUCT_ID_PATTERN.search(href)
            if match:
                return match.group(1)

        return None

    def _go_to_next_page(self) -> bool:
        """Navigate to the next search results page if available."""
        next_button = self._page.locator(NEXT_PAGE_SELECTOR)
        if next_button.count() == 0:
            return False

        next_href = next_button.first.get_attribute("href")
        if not next_href:
            return False

        next_url = urljoin(
            self._settings.myntra_base_url.rstrip("/") + "/", next_href
        )
        logger.debug("Navigating to next Myntra page: {}", next_url)

        try:
            navigate_with_retry(self._page, next_url, self._settings, wait_until="domcontentloaded")
            self._page.wait_for_timeout(1_000)
            return True
        except Exception as exc:
            logger.error("Failed to load next Myntra page: {}", exc)
            return False
