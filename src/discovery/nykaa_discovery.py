"""Nykaa India product discovery engine."""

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

MARKETPLACE_NAME = "Nykaa"

# ---------------------------------------------------------------------------
# Nykaa DOM selectors
# ---------------------------------------------------------------------------

PRODUCT_CARD_SELECTOR = "div.productWrapper, div.css-17nge1h, div.product-listing"
PRODUCT_LINK_SELECTOR = "a[href*='/p/']"
PRODUCT_TITLE_SELECTOR = "img.css-11gn9r6, img[alt]"
PRODUCT_IMAGE_SELECTOR = "img.css-11gn9r6, img[alt]"

NYKAA_PRODUCT_ID_PATTERN = re.compile(r"/p/(\d+)(?:\?|$)")
NEXT_PAGE_SELECTOR = "a[aria-label='next'], a[aria-label='Next'], button.css-1h39f4j:last-of-type"
NO_RESULTS_SELECTOR = "div.css-1rd5waj:has-text('no results'), div.css-1rd5waj:has-text('No product found')"


class NykaaDiscoveryEngine(BaseDiscoveryEngine):
    """Discovers brand products on Nykaa India via search and pagination.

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
        """Run full Nykaa discovery for the configured brand.

        Returns:
            List of ``Product`` records discovered across all result pages.
        """
        logger.info("Searching Nykaa India for brand: {}", self._settings.brand_name)
        self._warm_up_session()
        self._navigate_to_search()

        all_products: list[Product] = []
        page_number = 1

        with tqdm(
            total=self._settings.max_pages, desc="Nykaa pages", unit="page"
        ) as progress:
            while page_number <= self._settings.max_pages:
                logger.info("Nykaa Page {}", page_number)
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
                logger.info("Moving to Nykaa Page {}", page_number)

        logger.info(
            "Finished Nykaa discovery. Total raw products: {}", len(all_products)
        )
        return all_products

    def _warm_up_session(self) -> None:
        """Visit Nykaa homepage to establish cookies and locale context."""
        homepage = self._settings.nykaa_base_url.rstrip("/")
        logger.debug("Warming up Nykaa session at {}", homepage)
        navigate_with_retry(self._page, homepage, self._settings, wait_until="domcontentloaded")
        self._page.wait_for_timeout(1_500)

    def _navigate_to_search(self) -> None:
        """Open the brand search results page."""
        url = self._settings.nykaa_search_url
        logger.debug("Navigating to Nykaa search URL: {}", url)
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
            logger.debug("Nykaa: Skipping card — missing product name")
            return None

        if not product_url:
            logger.debug("Nykaa: Skipping {} — missing product URL", name)
            return None

        if not product_id:
            logger.debug("Nykaa: Skipping {} — could not extract product ID", name)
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
        """Read the product title from a Nykaa result card."""
        for selector in PRODUCT_TITLE_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                title = (locator.first.get_attribute("title") or "").strip()
                if title:
                    return title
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
        """Read the product link from a Nykaa result card."""
        for selector in PRODUCT_LINK_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                href = (locator.first.get_attribute("href") or "").strip()
                if href:
                    return (
                        "https://www.nykaa.com" + href
                        if href.startswith("/")
                        else href
                    )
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
        """Extract the Nykaa product ID from a product card.

        Nykaa product IDs are numeric and found in the product URL
        as ``/p/{ID}``.
        """
        for selector in PRODUCT_LINK_SELECTOR.split(", "):
            locator = card.locator(selector.strip())
            if locator.count() > 0:
                href = (locator.first.get_attribute("href") or "").strip()
                match = NYKAA_PRODUCT_ID_PATTERN.search(href)
                if match:
                    return match.group(1)

        all_links = card.locator("a")
        for i in range(all_links.count()):
            href = (all_links.nth(i).get_attribute("href") or "").strip()
            match = NYKAA_PRODUCT_ID_PATTERN.search(href)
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
            self._settings.nykaa_base_url.rstrip("/") + "/", next_href
        )
        logger.debug("Navigating to next Nykaa page: {}", next_url)

        try:
            navigate_with_retry(self._page, next_url, self._settings, wait_until="domcontentloaded")
            self._page.wait_for_timeout(1_000)
            return True
        except Exception as exc:
            logger.error("Failed to load next Nykaa page: {}", exc)
            return False
