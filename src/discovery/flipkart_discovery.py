"""Flipkart India product discovery engine."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urljoin

from loguru import logger
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from tqdm import tqdm

from config.settings import Settings
from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.models.product import Product
from src.utils.navigation import navigate_with_retry

MARKETPLACE_NAME = "Flipkart"

# ---------------------------------------------------------------------------
# Flipkart India DOM selectors (updated for current layout)
# ---------------------------------------------------------------------------
# Product cards use data-id attributes — the most stable selector.
PRODUCT_CARD_SELECTOR = "div[data-id]"
PRODUCT_LINK_SELECTOR = "a[href*='/p/']"
PRODUCT_IMAGE_SELECTOR = "img"
PID_FROM_DATA_ID = True  # data-id attribute on card div = product ID
NEXT_PAGE_SELECTOR = "a.i2eZXn, a[href*='page=']"
CLOSE_LOGIN_POPUP_SELECTOR = "button._2KpZ6l._2doB45"
NO_RESULTS_SELECTOR = "div._1jJQdf, div.b4fJkK"


class FlipkartDiscoveryEngine(BaseDiscoveryEngine):
    """Discovers brand products on Flipkart India via search and pagination.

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
        """Run full Flipkart discovery for the configured brand.

        Returns:
            List of ``Product`` records discovered across all result pages.
        """
        logger.info("Searching Flipkart India for brand: {}", self._settings.brand_name)
        self._warm_up_session()
        self._navigate_to_search()
        self._dismiss_login_popup()

        all_products: list[Product] = []
        page_number = 1

        with tqdm(
            total=self._settings.max_pages, desc="Flipkart pages", unit="page"
        ) as progress:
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
                        "Reached MAX_PAGES limit ({})", self._settings.max_pages
                    )
                    break

                if not self._go_to_next_page():
                    logger.info("No next page available. Stopping pagination.")
                    break

                page_number += 1
                logger.info("Moving to Page {}", page_number)

        logger.info(
            "Finished Flipkart discovery. Total raw products: {}", len(all_products)
        )
        return all_products

    def _warm_up_session(self) -> None:
        """Visit Flipkart homepage to establish cookies and locale context."""
        homepage = self._settings.flipkart_base_url.rstrip("/")
        logger.debug("Warming up session at {}", homepage)
        navigate_with_retry(self._page, homepage, self._settings, wait_until="domcontentloaded")
        self._page.wait_for_timeout(1_500)

    def _navigate_to_search(self) -> None:
        """Open the brand search results page."""
        url = self._settings.flipkart_search_url
        logger.debug("Navigating to search URL: {}", url)
        navigate_with_retry(self._page, url, self._settings, wait_until="domcontentloaded")
        self._page.wait_for_timeout(1_000)

    def _dismiss_login_popup(self) -> None:
        """Close the Flipkart login popup if it appears."""
        popup = self._page.locator(CLOSE_LOGIN_POPUP_SELECTOR)
        if popup.count() > 0:
            try:
                popup.first.click()
                logger.debug("Dismissed Flipkart login popup")
                self._page.wait_for_timeout(500)
            except Exception:
                logger.debug("Login popup dismiss failed (non-critical)")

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
        fsn = self._extract_fsn(card)
        name = self._extract_product_name(card)
        product_url = self._extract_product_url(card)
        image_url = self._extract_image_url(card)

        if not name:
            logger.debug("Skipping card — missing product name")
            return None

        if not product_url:
            logger.debug("Skipping {} — missing product URL", name)
            return None

        if not fsn:
            logger.debug("Skipping {} — could not extract FSN", name)
            return None

        return Product(
            marketplace=MARKETPLACE_NAME,
            product_id=fsn,
            name=name,
            url=product_url,
            image_url=image_url,
            discovered_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _extract_product_name(card) -> str:
        """Read the product title from a Flipkart result card.

        Primary: image alt text (most reliable on current layout).
        Fallback: link title or inner text.
        """
        img = card.locator(PRODUCT_IMAGE_SELECTOR)
        if img.count() > 0:
            alt = (img.first.get_attribute("alt") or "").strip()
            if alt:
                return alt

        link = card.locator(PRODUCT_LINK_SELECTOR)
        if link.count() > 0:
            title = (link.first.get_attribute("title") or "").strip()
            if title:
                return title
            text = (link.first.inner_text() or "").strip()
            if text:
                return text

        return ""

    @staticmethod
    def _extract_product_url(card) -> str:
        """Read the product link from a Flipkart result card."""
        link = card.locator(PRODUCT_LINK_SELECTOR)
        if link.count() > 0:
            href = (link.first.get_attribute("href") or "").strip()
            if href:
                return "https://www.flipkart.com" + href if href.startswith("/") else href
        return ""

    @staticmethod
    def _extract_image_url(card) -> str | None:
        """Read the primary image URL from a result card."""
        img = card.locator(PRODUCT_IMAGE_SELECTOR)
        if img.count() > 0:
            src = (img.first.get_attribute("src") or "").strip()
            if src:
                return src
        return None

    @staticmethod
    def _extract_fsn(card) -> str | None:
        """Extract the Flipkart Serial Number (FSN) from a product card.

        Primary: data-id attribute on the card div.
        Fallback: pid= parameter in the product link URL.
        """
        data_id = (card.get_attribute("data-id") or "").strip()
        if data_id:
            return data_id

        link = card.locator(PRODUCT_LINK_SELECTOR)
        if link.count() > 0:
            href = (link.first.get_attribute("href") or "").strip()
            match = re.search(r"pid=([A-Z0-9]+)", href)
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
            self._settings.flipkart_base_url.rstrip("/") + "/", next_href
        )
        logger.debug("Navigating to next page: {}", next_url)

        try:
            navigate_with_retry(self._page, next_url, self._settings, wait_until="domcontentloaded")
            self._page.wait_for_timeout(1_000)
            return True
        except Exception as exc:
            logger.error("Failed to load next page: {}", exc)
            return False
