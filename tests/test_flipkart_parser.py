"""Unit tests for FlipkartProductParser.

All tests mock the Playwright Page and Locator objects to verify parsing
logic without a live browser.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, PropertyMock

import pytest

from src.models.product import Product
from src.models.product_snapshot import StockStatus
from src.parsers.flipkart_product_parser import FlipkartProductParser


def _make_product(
    fsn: str = "FKTEST1234",
    name: str = "Dermatouch Sunscreen",
    url: str = "https://www.flipkart.com/product/p/FKTEST1234",
) -> Product:
    """Create a minimal ``Product`` for Flipkart parser tests."""
    return Product(
        marketplace="Flipkart",
        product_id=fsn,
        name=name,
        url=url,
        discovered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def _build_mock_page(
    url: str = "https://www.flipkart.com/product/p/FKTEST1234",
    title: str = "Flipkart Product",
    json_ld: str | None = None,
    selector_map: dict[str, str | None] | None = None,
    has_add_to_cart: bool = True,
    has_notify_me: bool = False,
    oos_text: str | None = None,
    body_text: str = "",
) -> MagicMock:
    """Build a mock Playwright Page for Flipkart tests."""
    page = MagicMock()
    type(page).url = PropertyMock(return_value=url)
    page.title.return_value = title
    page.locator.return_value.inner_text.return_value = body_text

    if selector_map is None:
        selector_map = {}

    def _locator(selector: str) -> MagicMock:
        loc = MagicMock()

        if selector == 'script[type="application/ld+json"]':
            if json_ld is not None:
                loc.count.return_value = 1
                loc.nth.return_value.inner_text.return_value = json_ld
            else:
                loc.count.return_value = 0
            return loc

        if "_16FRkq" in selector or "_1Ccnzc" in selector:
            if oos_text is not None:
                loc.count.return_value = 1
                loc.first.inner_text.return_value = oos_text
            else:
                loc.count.return_value = 0
            return loc

        if selector == "button._2KpZ6l:not(._2doB45)":
            loc.count.return_value = 1 if has_notify_me else 0
            if has_notify_me:
                loc.first.is_visible.return_value = True
            return loc

        if "_2doB45" in selector or "_3vug3o" in selector:
            loc.count.return_value = 1 if has_add_to_cart else 0
            if has_add_to_cart:
                loc.first.is_visible.return_value = True
            return loc

        if selector == "body":
            loc.inner_text.return_value = body_text
            return loc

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


class TestFlipkartPriceExtraction:
    """Verify selling price extraction from multiple strategies."""

    def test_price_from_json_ld(self) -> None:
        json_ld = '{"@type":"Product","offers":{"price":"499","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 499.0

    def test_price_from_json_ld_with_commas(self) -> None:
        json_ld = '{"@type":"Product","offers":{"price":"1,499","priceCurrency":"INR"}}'
        page = _build_mock_page(json_ld=json_ld)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 1499.0

    def test_price_from_dom_selector(self) -> None:
        page = _build_mock_page(
            selector_map={"._30jeq3._16Jk6d": "₹299"}
        )
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price == 299.0

    def test_price_none_when_no_sources(self) -> None:
        page = _build_mock_page(has_add_to_cart=False)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None


# ---------------------------------------------------------------------------
# MRP extraction tests
# ---------------------------------------------------------------------------


class TestFlipkartMrpExtraction:
    """Verify MRP extraction and fallback behavior."""

    def test_mrp_from_json_ld(self) -> None:
        json_ld = (
            '{"@type":"Product","offers":{'
            '"price":"499","highPrice":"799","priceCurrency":"INR"}}'
        )
        page = _build_mock_page(json_ld=json_ld)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp == 799.0

    def test_mrp_from_dom_selector(self) -> None:
        page = _build_mock_page(selector_map={"._3I9_wc": "₹799"})
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp == 799.0

    def test_mrp_none_when_absent(self) -> None:
        page = _build_mock_page(has_add_to_cart=False)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.mrp is None


# ---------------------------------------------------------------------------
# Stock status tests
# ---------------------------------------------------------------------------


class TestFlipkartStockStatus:
    """Verify stock status classification."""

    def test_in_stock_from_add_to_cart(self) -> None:
        page = _build_mock_page(has_add_to_cart=True)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.IN_STOCK

    def test_out_of_stock_from_notify_me(self) -> None:
        page = _build_mock_page(has_add_to_cart=False, has_notify_me=True)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_out_of_stock_from_text(self) -> None:
        page = _build_mock_page(
            has_add_to_cart=False,
            oos_text="Out of Stock",
        )
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_stock_from_body_text_in_stock(self) -> None:
        page = _build_mock_page(
            has_add_to_cart=False,
            has_notify_me=False,
            body_text="Price: 499. Add to Cart. Free delivery.",
        )
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.IN_STOCK

    def test_stock_from_body_text_out_of_stock(self) -> None:
        page = _build_mock_page(
            has_add_to_cart=False,
            has_notify_me=False,
            body_text="Price: 499. Currently unavailable.",
        )
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK


# ---------------------------------------------------------------------------
# Error guard tests
# ---------------------------------------------------------------------------


class TestFlipkartPageGuards:
    """Verify parser guards against captcha and error pages."""

    def test_captcha_raises(self) -> None:
        page = _build_mock_page(url="https://www.flipkart.com/captcha/blocked")
        parser = FlipkartProductParser()

        with pytest.raises(ValueError, match="Captcha"):
            parser.parse(page, _make_product())

    def test_404_raises(self) -> None:
        page = _build_mock_page(title="Oops! Page not found")
        parser = FlipkartProductParser()

        with pytest.raises(ValueError, match="Page not found"):
            parser.parse(page, _make_product())


# ---------------------------------------------------------------------------
# Malformed page tests
# ---------------------------------------------------------------------------


class TestFlipkartMalformedPages:
    """Verify graceful handling of pages with missing or malformed data."""

    def test_empty_page_returns_none_prices(self) -> None:
        page = _build_mock_page(has_add_to_cart=False)
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None
        assert snapshot.mrp is None
        assert snapshot.discount_percent is None

    def test_invalid_json_ld_ignored(self) -> None:
        page = _build_mock_page(json_ld="not valid json {{{")
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, _make_product())

        assert snapshot.selling_price is None

    def test_snapshot_has_required_fields(self) -> None:
        page = _build_mock_page(has_add_to_cart=False)
        product = _make_product()
        parser = FlipkartProductParser()

        snapshot = parser.parse(page, product)

        assert snapshot.marketplace == "Flipkart"
        assert snapshot.product_id == "FKTEST1234"
        assert snapshot.product_name == "Dermatouch Sunscreen"
        assert snapshot.currency == "INR"
        assert snapshot.scraped_at is not None
