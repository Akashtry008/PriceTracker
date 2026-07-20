"""Amazon product page parser — extracts price, MRP, discount, and stock.

All Amazon-specific CSS selectors and DOM knowledge live in this module.
The scraper never references selectors directly, making this the single
place to update when Amazon changes its page structure.
"""

from __future__ import annotations

import json
from typing import Any

from loguru import logger
from playwright.sync_api import Page

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.utils.price_parser import compute_discount as _compute_discount
from src.utils.price_parser import parse_price_string as _parse_price_string
from src.utils.stock_classifier import classify_stock_status as _classify_stock_status

# ---------------------------------------------------------------------------
# Amazon India DOM selectors — update here when Amazon changes its HTML.
# ---------------------------------------------------------------------------

# JSON-LD script tag containing Product schema
JSON_LD_SCRIPT_SELECTOR = 'script[type="application/ld+json"]'

# Meta tags
META_PRICE_SELECTOR = 'meta[name="twitter:data1"]'
META_MRP_SELECTOR = 'meta[name="twitter:label1"]'

# Price container IDs (Amazon uses several depending on page variant)
PRICE_SELECTORS = [
    "#priceblock_ourprice",
    "#priceblock_dealprice",
    "#priceblock_saleprice",
    "#priceblock_otp_price",
    "#corePrice_feature_div span.a-price span.a-offscreen",
    "#corePriceDisplay_desktop_feature_div span.a-price span.a-offscreen",
    "#apex_offerDisplay_desktop span.a-price span.a-offscreen",
    "#tp_price_block_total_price_ww span.a-price span.a-offscreen",
    "#apex_desktop span.a-price span.a-offscreen",
]

MRP_SELECTORS = [
    "#priceblock_listprice",
    "#priceBlockDealPrice_MRRP",
    ".a-text-price span.a-offscreen",
    "#corePrice_feature_div .a-text-price span.a-offscreen",
    "#corePriceDisplay_desktop_feature_div .a-text-price span.a-offscreen",
    "#apex_offerDisplay_desktop .a-text-price span.a-offscreen",
]

# Availability indicators
AVAILABILITY_SELECTOR = "#availability span"
AVAILABILITY_INNER_SELECTOR = "#availability"


class AmazonProductParser:
    """Extracts price and stock data from an Amazon product page.

    Strategy priority for price extraction:
        1. JSON-LD structured data (most stable)
        2. Twitter meta tags
        3. Stable element IDs and ``a-offscreen`` price spans
        4. CSS fallback selectors

    All selectors are contained within this class — the scraper layer
    never touches the DOM directly.
    """

    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        """Parse a loaded Amazon product page into a ``ProductSnapshot``.

        Args:
            page: A Playwright ``Page`` already navigated to the product URL.
            product: The discovery ``Product`` record for this listing.

        Returns:
            A populated ``ProductSnapshot``. Fields that could not be
            extracted are set to ``None`` (prices) or ``UNKNOWN`` (stock).

        Raises:
            ValueError: If the page is completely unparseable (captcha,
                404, or no content at all). The scraper catches this and
                creates a fallback snapshot.
        """
        self._guard_page(page)

        selling_price = self._extract_price(page)
        mrp = self._extract_mrp(page)
        discount_percent = self._compute_discount(selling_price, mrp)
        stock_status = self._extract_stock_status(page)

        logger.debug(
            "Parsed — price={} mrp={} discount={} stock={}",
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

        if "captcha" in url.lower() or "validateCaptcha" in url:
            logger.warning("Captcha page detected at {}", url)
            raise ValueError(f"Captcha detected: {url}")

        title = page.title().lower()
        if "page not found" in title or "sorry" in title:
            logger.warning("404 / error page detected: {}", page.title())
            raise ValueError(f"Page not found: {url}")

    # ------------------------------------------------------------------
    # Price extraction — tries multiple strategies
    # ------------------------------------------------------------------

    def _extract_price(self, page: Page) -> float | None:
        """Extract the current selling price from the page.

        Tries JSON-LD first, then meta tags, then DOM selectors.
        """
        price = self._price_from_json_ld(page)
        if price is not None:
            return price

        price = self._price_from_meta(page)
        if price is not None:
            return price

        price = self._price_from_selectors(page, PRICE_SELECTORS)
        if price is not None:
            return price

        logger.debug("Could not extract selling price")
        return None

    def _extract_mrp(self, page: Page) -> float | None:
        """Extract the MRP (maximum retail price) from the page."""
        mrp = self._mrp_from_json_ld(page)
        if mrp is not None:
            return mrp

        mrp = self._mrp_from_selectors(page)
        if mrp is not None:
            return mrp

        logger.debug("Could not extract MRP")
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
        return self._parse_price_string(str(raw_price)) if raw_price else None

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
        return self._parse_price_string(str(high_price)) if high_price else None

    # ------------------------------------------------------------------
    # Meta tag extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _price_from_meta(page: Page) -> float | None:
        """Extract selling price from Twitter meta tags."""
        locator = page.locator(META_PRICE_SELECTOR)
        if locator.count() == 0:
            return None

        content = locator.first.get_attribute("content")
        if not content:
            return None

        return AmazonProductParser._parse_price_string(content)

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
            price = AmazonProductParser._parse_price_string(text)
            if price is not None:
                return price

        return None

    def _mrp_from_selectors(self, page: Page) -> float | None:
        """Try each MRP selector and return the first valid price."""
        return self._price_from_selectors(page, MRP_SELECTORS)

    # ------------------------------------------------------------------
    # Stock status extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_stock_status(page: Page) -> StockStatus:
        """Determine stock availability from the page.

        Checks the ``#availability`` section first, then falls back to
        body text scanning.
        """
        # Strategy 1: availability span
        locator = page.locator(AVAILABILITY_SELECTOR)
        if locator.count() > 0:
            text = (locator.first.inner_text() or "").strip()
            if text:
                return AmazonProductParser._classify_stock_text(text)

        # Strategy 2: availability div inner text
        div_locator = page.locator(AVAILABILITY_INNER_SELECTOR)
        if div_locator.count() > 0:
            text = (div_locator.first.inner_text() or "").strip()
            if text:
                return AmazonProductParser._classify_stock_text(text)

        # Strategy 3: add-to-cart button presence
        add_to_cart = page.locator("#add-to-cart-button")
        if add_to_cart.count() > 0:
            return StockStatus.IN_STOCK

        # Strategy 4: buy-now button
        buy_now = page.locator("#buy-now-button")
        if buy_now.count() > 0:
            return StockStatus.IN_STOCK

        logger.debug("Could not determine stock status — defaulting to UNKNOWN")
        return StockStatus.UNKNOWN

    @staticmethod
    def _classify_stock_text(text: str) -> StockStatus:
        """Classify raw availability text into a normalized ``StockStatus``."""
        return _classify_stock_status(text)

    # ------------------------------------------------------------------
    # Price parsing utilities
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_price_string(raw: str) -> float | None:
        """Parse a price string like ``₹1,499`` or ``1499.00`` into a float."""
        return _parse_price_string(raw)

    # ------------------------------------------------------------------
    # Discount computation
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_discount(
        selling_price: float | None, mrp: float | None
    ) -> float | None:
        """Compute discount percentage from selling price and MRP."""
        return _compute_discount(selling_price, mrp)
