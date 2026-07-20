"""Unit tests for AmazonProductParser.

All tests mock the Playwright Page and Locator objects to verify parsing
logic without a live browser. Tests cover price extraction strategies,
MRP fallback, discount computation, stock status classification,
and error guards.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, PropertyMock

import pytest

from src.models.product import Product
from src.models.product_snapshot import StockStatus
from src.parsers.amazon_product_parser import AmazonProductParser

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_product(
    asin: str = "B0TEST1234",
    name: str = "Dermatouch Sunscreen",
    url: str = "https://www.amazon.in/dp/B0TEST1234",
) -> Product:
    """Create a minimal ``Product`` for parser tests."""
    return Product(
        marketplace="Amazon",
        product_id=asin,
        name=name,
        url=url,
        discovered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def _build_mock_page(
    url: str = "https://www.amazon.in/dp/B0TEST1234",
    title: str = "Amazon Product",
    json_ld: str | None = None,
    selector_map: dict[str, str | None] | None = None,
    availability_text: str | None = None,
    has_add_to_cart: bool = True,
    has_buy_now: bool = False,
) -> MagicMock:
    """Build a mock Playwright Page with configurable responses.

    Args:
        url: Simulated page URL.
        title: Simulated page title.
        json_ld: Raw JSON-LD script content. None = no script found.
        selector_map: Maps CSS selector -> inner_text response.
            None or missing selector -> locator.count() returns 0.
        availability_text: Text inside ``#availability span``.
        has_add_to_cart: Whether ``#add-to-cart-button`` exists.
        has_buy_now: Whether ``#buy-now-button`` exists.
    """
    page = MagicMock()
    type(page).url = PropertyMock(return_value=url)
    page.title.return_value = title

    if selector_map is None:
        selector_map = {}

    def _locator(selector: str) -> MagicMock:
        loc = MagicMock()

        # JSON-LD script
        if selector == 'script[type="application/ld+json"]':
            if json_ld is not None:
                loc.count.return_value = 1
                loc.nth.return_value.inner_text.return_value = json_ld
            else:
                loc.count.return_value = 0
            return loc

        # Availability selectors
        if selector == "#availability span":
            if availability_text is not None:
                loc.count.return_value = 1
                loc.first.inner_text.return_value = availability_text
            else:
                loc.count.return_value = 0
            return loc

        if selector == "#availability":
            if availability_text is not None:
                loc.count.return_value = 1
                loc.first.inner_text.return_value = availability_text
            else:
                loc.count.return_value = 0
            return loc

        # Add-to-cart / buy-now buttons
        if selector == "#add-to-cart-button":
            loc.count.return_value = 1 if has_add_to_cart else 0
            return loc

        if selector == "#buy-now-button":
            loc.count.return_value = 1 if has_buy_now else 0
            return loc

        # All other selectors use the selector_map
        if selector in selector_map:
            value = selector_map[selector]
            if value is not None:
                loc.count.return_value = 1
                loc.first.inner_text.return_value = value
            else:
                loc.count.return_value = 0
        else:
            loc.count.return_value = 0

        return loc

    page.locator.side_effect = _locator
    return page


# ---------------------------------------------------------------------------
# Price extraction tests
# ---------------------------------------------------------------------------


class TestPriceExtraction:
    """Verify selling price extraction from multiple strategies."""

    def test_price_from_json_ld(self) -> None:
        """JSON-LD offers.price is preferred over DOM selectors."""
        json_ld = '{"@type":"Product","offers":{"price":"499","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 499.0

    def test_price_from_json_ld_with_commas(self) -> None:
        """JSON-LD prices with commas parse correctly."""
        json_ld = '{"@type":"Product","offers":{"price":"1,499","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 1499.0

    def test_price_from_json_ld_low_price(self) -> None:
        """Falls back to lowPrice when price is absent."""
        json_ld = '{"@type":"Product","offers":{"lowPrice":"399","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 399.0

    def test_price_from_offscreen_selector(self) -> None:
        """Falls back to a-offscreen price span when JSON-LD is absent."""
        page = _build_mock_page(
            selector_map={
                "#corePrice_feature_div span.a-price span.a-offscreen": "₹299",
            }
        )
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 299.0

    def test_price_from_apex_selector(self) -> None:
        """Falls back to apex_desktop a-offscreen price."""
        page = _build_mock_page(
            selector_map={
                "#apex_desktop span.a-price span.a-offscreen": "₹599",
            }
        )
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 599.0

    def test_price_none_when_no_sources(self) -> None:
        """Returns None when no price source is available."""
        page = _build_mock_page()
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None

    def test_price_with_rupee_symbol(self) -> None:
        """Currency symbols are stripped before parsing."""
        page = _build_mock_page(
            selector_map={
                "#corePrice_feature_div span.a-price span.a-offscreen": "₹ 1,999",
            }
        )
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 1999.0


# ---------------------------------------------------------------------------
# MRP extraction tests
# ---------------------------------------------------------------------------


class TestMrpExtraction:
    """Verify MRP extraction and fallback behavior."""

    def test_mrp_from_json_ld(self) -> None:
        """Extracts highPrice from JSON-LD as MRP."""
        json_ld = (
            '{"@type":"Product","offers":{'
            '"price":"499","highPrice":"799","priceCurrency":"INR"}}'
        )
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp == 799.0

    def test_mrp_from_text_price(self) -> None:
        """Extracts MRP from .a-text-price span."""
        page = _build_mock_page(
            selector_map={
                ".a-text-price span.a-offscreen": "₹799",
            }
        )
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp == 799.0

    def test_mrp_none_when_absent(self) -> None:
        """Returns None when MRP is not on the page."""
        page = _build_mock_page()
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp is None


# ---------------------------------------------------------------------------
# Discount computation tests
# ---------------------------------------------------------------------------


class TestDiscountComputation:
    """Verify discount percentage calculation."""

    def test_discount_computed(self) -> None:
        """Discount is computed when both prices are present."""
        json_ld = (
            '{"@type":"Product","offers":{'
            '"price":"399","highPrice":"999","priceCurrency":"INR"}}'
        )
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        expected = round(((999 - 399) / 999) * 100, 2)
        assert snapshot.discount_percent == expected

    def test_discount_none_when_no_mrp(self) -> None:
        """Discount is None when MRP is missing."""
        json_ld = '{"@type":"Product","offers":{"price":"499","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.discount_percent is None

    def test_discount_none_when_mrp_equals_price(self) -> None:
        """Discount is None when MRP equals selling price (no discount)."""
        json_ld = (
            '{"@type":"Product","offers":{'
            '"price":"499","highPrice":"499","priceCurrency":"INR"}}'
        )
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.discount_percent is None

    def test_discount_none_when_mrp_less_than_price(self) -> None:
        """Discount is None when MRP < selling price (data inconsistency)."""
        json_ld = (
            '{"@type":"Product","offers":{'
            '"price":"699","highPrice":"499","priceCurrency":"INR"}}'
        )
        page = _build_mock_page(json_ld=json_ld)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.discount_percent is None


# ---------------------------------------------------------------------------
# Stock status tests
# ---------------------------------------------------------------------------


class TestStockStatus:
    """Verify stock status classification from availability text."""

    def test_in_stock(self) -> None:
        """Detects 'In Stock' from availability span."""
        page = _build_mock_page(availability_text="In Stock.")
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.IN_STOCK

    def test_out_of_stock(self) -> None:
        """Detects 'Out of Stock' from availability text."""
        page = _build_mock_page(availability_text="Out of Stock.")
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_currently_unavailable(self) -> None:
        """Detects 'Currently unavailable' as out of stock."""
        page = _build_mock_page(availability_text="Currently unavailable.")
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_temporarily_unavailable(self) -> None:
        """Detects 'Temporarily unavailable' as out of stock."""
        page = _build_mock_page(availability_text="Temporarily unavailable.")
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_stock_unknown_when_no_availability(self) -> None:
        """Defaults to UNKNOWN when availability section is absent."""
        page = _build_mock_page(has_add_to_cart=False)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.UNKNOWN

    def test_stock_inferred_from_add_to_cart(self) -> None:
        """Infers IN_STOCK when add-to-cart button exists but availability text is missing."""
        page = _build_mock_page(has_add_to_cart=True, availability_text=None)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.IN_STOCK


# ---------------------------------------------------------------------------
# Error guard tests
# ---------------------------------------------------------------------------


class TestPageGuards:
    """Verify parser guards against captcha and error pages."""

    def test_captcha_raises(self) -> None:
        """Raises ValueError when the URL contains 'captcha'."""
        page = _build_mock_page(url="https://www.amazon.in/errors/validateCaptcha")
        parser = AmazonProductParser()

        with pytest.raises(ValueError, match="Captcha"):
            parser.parse(page, _make_product())

    def test_404_raises(self) -> None:
        """Raises ValueError when the page title indicates a 404."""
        page = _build_mock_page(title="Sorry! Something went wrong!")
        parser = AmazonProductParser()

        with pytest.raises(ValueError, match="Page not found"):
            parser.parse(page, _make_product())


# ---------------------------------------------------------------------------
# Malformed page tests
# ---------------------------------------------------------------------------


class TestMalformedPages:
    """Verify graceful handling of pages with missing or malformed data."""

    def test_empty_page_returns_none_prices(self) -> None:
        """A page with no content produces None prices and UNKNOWN stock."""
        page = _build_mock_page(has_add_to_cart=False)
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None
        assert snapshot.mrp is None
        assert snapshot.discount_percent is None
        assert snapshot.stock_status == StockStatus.UNKNOWN

    def test_invalid_json_ld_ignored(self) -> None:
        """Malformed JSON-LD is skipped without crashing."""
        page = _build_mock_page(json_ld="not valid json {{{")
        parser = AmazonProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None

    def test_snapshot_has_required_fields(self) -> None:
        """Even a failed parse produces a snapshot with all required fields."""
        page = _build_mock_page(has_add_to_cart=False)
        product = _make_product()
        parser = AmazonProductParser()

        snapshot = parser.parse(page, product)

        assert snapshot.marketplace == "Amazon"
        assert snapshot.product_id == "B0TEST1234"
        assert snapshot.product_name == "Dermatouch Sunscreen"
        assert snapshot.product_url == "https://www.amazon.in/dp/B0TEST1234"
        assert snapshot.currency == "INR"
        assert snapshot.scraped_at is not None


# ---------------------------------------------------------------------------
# Price parsing utility tests
# ---------------------------------------------------------------------------


class TestPriceParsing:
    """Verify the internal price string parser handles edge cases."""

    def test_parse_plain_number(self) -> None:
        assert AmazonProductParser._parse_price_string("499") == 499.0

    def test_parse_with_commas(self) -> None:
        assert AmazonProductParser._parse_price_string("19,999") == 19999.0

    def test_parse_with_rupee_symbol(self) -> None:
        assert AmazonProductParser._parse_price_string("₹499") == 499.0

    def test_parse_with_symbol_and_commas(self) -> None:
        assert AmazonProductParser._parse_price_string("₹1,499") == 1499.0

    def test_parse_with_spaces(self) -> None:
        assert AmazonProductParser._parse_price_string("₹ 299.00") == 299.0

    def test_parse_empty_string(self) -> None:
        assert AmazonProductParser._parse_price_string("") is None

    def test_parse_no_digits(self) -> None:
        assert AmazonProductParser._parse_price_string("N/A") is None

    def test_parse_decimal_price(self) -> None:
        assert AmazonProductParser._parse_price_string("499.99") == 499.99
