"""Myntra product page parser — extracts price, MRP, discount, and stock.

All Myntra-specific CSS selectors and DOM knowledge live in this module.
The scraper never references selectors directly, making this the single
place to update when Myntra changes its page structure.
"""

from __future__ import annotations

import json
import re
from typing import Any

from loguru import logger
from playwright.sync_api import Page

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.utils.price_parser import compute_discount as _compute_discount
from src.utils.price_parser import parse_price_string as _parse_price_string
from src.utils.stock_classifier import classify_stock_status as _classify_stock_status

# ---------------------------------------------------------------------------
# Myntra DOM selectors — update here when Myntra changes its HTML.
# ---------------------------------------------------------------------------

JSON_LD_SCRIPT_SELECTOR = 'script[type="application/ld+json"]'

# Price selectors (Myntra uses several page variants)
PRICE_SELECTORS = [
    "span.pdp-price-mrp",
    "span.pdp-price-discount",
    "span[class*='pdp-price']",
    "div.pdp-pricing-container span.pdp-price-mrp",
    "span[class*='styles__price']",
]

MRP_SELECTORS = [
    "span.pdp-price-strike",
    "span.pdp-mrp",
    "span[class*='strike']",
    "span.pdp-price-mrp + span",
    "span.styles__originalPrice",
]

# Stock indicators
ADD_TO_BAG_SELECTOR = "button.pdp-add-to-bag, button[class*='pdp-add'], div.pdp-buying-zone button"
OUT_OF_STOCK_SELECTOR = "span.pdp-out-of-stock, div.pdp-buying-zone--disabled"
NOTIFY_ME_SELECTOR = "button.pdp-notify-me, button[class*='notify']"

OUT_OF_STOCK_PATTERNS = re.compile(
    r"out\s+of\s+stock|currently\s+unavailable|sold\s+out|notify\s+me|unavailable",
    re.IGNORECASE,
)

IN_STOCK_PATTERN = re.compile(r"add\s+to\s+bag|add\s+to\s+cart|in\s+stock", re.IGNORECASE)

MYNTRA_PRODUCT_ID_PATTERN = re.compile(r"[?&]p=(\d+)(?:&|$)")


class MyntraProductParser:
    """Extracts price and stock data from a Myntra product page.

    Strategy priority for price extraction:
        1. JSON-LD structured data (most stable)
        2. Myntra-specific CSS selectors (multiple variants)

    All selectors are contained within this class — the scraper layer
    never touches the DOM directly.
    """

    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        """Parse a loaded Myntra product page into a ``ProductSnapshot``.

        Args:
            page: A Playwright ``Page`` already navigated to the product URL.
            product: The discovery ``Product`` record for this listing.

        Returns:
            A populated ``ProductSnapshot``. Fields that could not be
            extracted are set to ``None`` (prices) or ``UNKNOWN`` (stock).

        Raises:
            ValueError: If the page is completely unparseable (captcha,
                404, or no content at all).
        """
        self._guard_page(page)

        selling_price = self._extract_price(page)
        mrp = self._extract_mrp(page)
        discount_percent = _compute_discount(selling_price, mrp)
        stock_status = self._extract_stock_status(page)

        logger.debug(
            "Myntra parsed — price={} mrp={} discount={} stock={}",
            selling_price,
            mrp,
            discount_percent,
            stock_status,
        )

        return ProductSnapshot(
            marketplace=product.marketplace,
            product_id=product.product_id,
            product_name=product.name,
            product_url=product.url,
            selling_price=selling_price,
            mrp=mrp,
            discount_percent=discount_percent,
            stock_status=stock_status,
        )

    # ------------------------------------------------------------------
    # Page guards
    # ------------------------------------------------------------------

    @staticmethod
    def _guard_page(page: Page) -> None:
        """Raise if the page is a captcha or a 404-style error page."""
        url = page.url

        if "captcha" in url.lower() or "blocked" in url.lower():
            logger.warning("Myntra captcha/block page detected at {}", url)
            raise ValueError(f"Captcha/block detected: {url}")

        title = page.title().lower()
        if "page not found" in title or "oops" in title or "error" in title:
            logger.warning("Myntra 404 / error page detected: {}", page.title())
            raise ValueError(f"Page not found: {url}")

    # ------------------------------------------------------------------
    # Price extraction — tries multiple strategies
    # ------------------------------------------------------------------

    def _extract_price(self, page: Page) -> float | None:
        """Extract the current selling price from the page.

        Tries JSON-LD first, then Myntra-specific selectors.
        """
        price = self._price_from_json_ld(page)
        if price is not None:
            return price

        price = self._price_from_selectors(page, PRICE_SELECTORS)
        if price is not None:
            return price

        logger.debug("Myntra: Could not extract selling price")
        return None

    def _extract_mrp(self, page: Page) -> float | None:
        """Extract the MRP (maximum retail price) from the page."""
        mrp = self._mrp_from_json_ld(page)
        if mrp is not None:
            return mrp

        mrp = self._price_from_selectors(page, MRP_SELECTORS)
        if mrp is not None:
            return mrp

        logger.debug("Myntra: Could not extract MRP")
        return None

    # ------------------------------------------------------------------
    # JSON-LD extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_json_ld_data(page: Page) -> dict[str, Any] | None:
        """Parse JSON-LD scripts and return the first Product graph node."""
        scripts = page.locator(JSON_LD_SCRIPT_SELECTOR)
        for i in range(scripts.count()):
            try:
                raw = scripts.nth(i).inner_text()
                data = json.loads(raw)

                if isinstance(data, dict) and data.get("@type") == "Product":
                    return data

                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and item.get("@type") == "Product":
                            return item

                if isinstance(data, dict):
                    graph = data.get("@graph", [])
                    for node in graph:
                        if isinstance(node, dict) and node.get("@type") == "Product":
                            return node
            except (json.JSONDecodeError, Exception):
                continue

        return None

    def _price_from_json_ld(self, page: Page) -> float | None:
        """Extract selling price from JSON-LD Product schema."""
        product_data = self._extract_json_ld_data(page)
        if product_data is None:
            return None

        offers = product_data.get("offers")
        if isinstance(offers, list):
            offers = offers[0] if offers else None

        if not isinstance(offers, dict):
            return None

        raw_price = offers.get("price") or offers.get("lowPrice")
        return _parse_price_string(str(raw_price)) if raw_price else None

    def _mrp_from_json_ld(self, page: Page) -> float | None:
        """Extract MRP from JSON-LD Product schema highPrice field."""
        product_data = self._extract_json_ld_data(page)
        if product_data is None:
            return None

        offers = product_data.get("offers")
        if isinstance(offers, list):
            offers = offers[0] if offers else None

        if not isinstance(offers, dict):
            return None

        high_price = offers.get("highPrice")
        return _parse_price_string(str(high_price)) if high_price else None

    # ------------------------------------------------------------------
    # DOM selector extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _price_from_selectors(page: Page, selectors: list[str]) -> float | None:
        """Try each selector in order and return the first valid price."""
        for selector in selectors:
            locator = page.locator(selector)
            if locator.count() == 0:
                continue

            text = locator.first.inner_text()
            price = _parse_price_string(text)
            if price is not None:
                return price

        return None

    # ------------------------------------------------------------------
    # Stock status extraction
    # ------------------------------------------------------------------

    def _extract_stock_status(self, page: Page) -> StockStatus:
        """Determine stock availability from the page.

        Checks for "Add to Bag" button, out-of-stock text indicators,
        and body text fallback.
        """
        add_to_bag = page.locator(ADD_TO_BAG_SELECTOR)
        if add_to_bag.count() > 0:
            try:
                if add_to_bag.first.is_visible():
                    return StockStatus.IN_STOCK
            except Exception:
                pass

        oos_locator = page.locator(OUT_OF_STOCK_SELECTOR)
        if oos_locator.count() > 0:
            text = (oos_locator.first.inner_text() or "").strip()
            if text:
                return _classify_stock_status(text)

        notify_me = page.locator(NOTIFY_ME_SELECTOR)
        if notify_me.count() > 0:
            try:
                if notify_me.first.is_visible():
                    return StockStatus.OUT_OF_STOCK
            except Exception:
                pass

        body_text = page.locator("body").inner_text()
        body_lower = body_text[:5000].lower()

        if "out of stock" in body_lower or "sold out" in body_lower or "currently unavailable" in body_lower:
            return StockStatus.OUT_OF_STOCK

        if "add to bag" in body_lower or "add to cart" in body_lower:
            return StockStatus.IN_STOCK

        logger.debug("Myntra: Could not determine stock status — defaulting to UNKNOWN")
        return StockStatus.UNKNOWN
