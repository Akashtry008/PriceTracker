"""Tests for Nykaa product parser with mock HTML pages."""

from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock, patch

import pytest

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.parsers.nykaa_product_parser import NykaaProductParser


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _product() -> Product:
    return Product(
        marketplace="Nykaa",
        product_id="12345",
        name="Test Nykaa Product",
        url="https://www.nykaa.com/test/p/12345",
    )


def _make_page(html: str = "", url: str = "https://www.nykaa.com/test/p/12345") -> MagicMock:
    """Create a mock Playwright Page with the given HTML content."""
    page = MagicMock()
    page.url = url
    page.title.return_value = "Test Product | Nykaa"

    def _inner_text(selector: str = None) -> str:
        return html

    page.locator.return_value.inner_text.side_effect = _inner_text
    page.locator.return_value.count.return_value = 0
    page.locator.return_value.first.inner_text.return_value = html
    page.locator.return_value.first.is_visible.return_value = True
    page.locator.return_value.first.get_attribute.return_value = None

    # Mock script tags for JSON-LD
    scripts = MagicMock()
    scripts.count.return_value = 0
    page.locator.return_value.nth.return_value.inner_text.return_value = ""

    return page


# ---------------------------------------------------------------------------
# Price extraction
# ---------------------------------------------------------------------------


class TestNykaaPriceExtraction:
    """Tests for Nykaa price parsing from JSON-LD and selectors."""

    def test_price_from_json_ld(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "499",
                "lowPrice": "499",
                "highPrice": "699",
            },
        }

        scripts = MagicMock()
        scripts.count.return_value = 1
        scripts.nth.return_value.inner_text.return_value = str(json_ld).replace("'", '"')

        page.locator.return_value.count.side_effect = lambda: 0
        original_locator = page.locator

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 1
                mock.nth.return_value.inner_text.return_value = str(json_ld).replace("'", '"')
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.selling_price == 499.0

    def test_price_none_when_no_sources(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()
        page.locator.return_value.count.return_value = 0

        snapshot = parser.parse(page, _product())
        assert snapshot.selling_price is None


# ---------------------------------------------------------------------------
# MRP extraction
# ---------------------------------------------------------------------------


class TestNykaaMrpExtraction:
    """Tests for Nykaa MRP parsing."""

    def test_mrp_from_json_ld(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "499",
                "highPrice": "699",
            },
        }

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 1
                mock.nth.return_value.inner_text.return_value = str(json_ld).replace("'", '"')
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.mrp == 699.0

    def test_mrp_none_when_absent(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()
        page.locator.return_value.count.return_value = 0

        snapshot = parser.parse(page, _product())
        assert snapshot.mrp is None


# ---------------------------------------------------------------------------
# Stock status
# ---------------------------------------------------------------------------


class TestNykaaStockStatus:
    """Tests for Nykaa stock detection."""

    def test_in_stock_from_add_to_bag(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if "add-to-bag" in selector or "add-to-cart" in selector:
                mock.count.return_value = 1
                mock.first.is_visible.return_value = True
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.stock_status == StockStatus.IN_STOCK

    def test_out_of_stock_from_text(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 0
            elif "out-of-stock" in selector or "out_of_stock" in selector:
                mock.count.return_value = 1
                mock.first.inner_text.return_value = "Out of Stock"
            elif selector == "body":
                mock.count.return_value = 1
                mock.inner_text.return_value = "Product is out of stock"
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK

    def test_stock_unknown_when_no_indicators(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()
        page.locator.return_value.count.return_value = 0

        snapshot = parser.parse(page, _product())
        assert snapshot.stock_status == StockStatus.UNKNOWN


# ---------------------------------------------------------------------------
# Page guards
# ---------------------------------------------------------------------------


class TestNykaaPageGuards:
    """Tests for Nykaa page guard logic."""

    def test_captcha_raises(self) -> None:
        parser = NykaaProductParser()
        page = _make_page(url="https://www.nykaa.com/captcha")

        with pytest.raises(ValueError, match="Captcha"):
            parser.parse(page, _product())

    def test_404_raises(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()
        page.title.return_value = "Page Not Found"

        with pytest.raises(ValueError, match="Page not found"):
            parser.parse(page, _product())


# ---------------------------------------------------------------------------
# Discount computation
# ---------------------------------------------------------------------------


class TestNykaaDiscount:
    """Tests for Nykaa discount calculation."""

    def test_discount_computed(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "499",
                "highPrice": "699",
            },
        }

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 1
                mock.nth.return_value.inner_text.return_value = str(json_ld).replace("'", '"')
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.discount_percent is not None
        assert snapshot.discount_percent > 0

    def test_discount_none_when_no_mrp(self) -> None:
        parser = NykaaProductParser()
        page = _make_page()
        page.locator.return_value.count.return_value = 0

        snapshot = parser.parse(page, _product())
        assert snapshot.discount_percent is None
