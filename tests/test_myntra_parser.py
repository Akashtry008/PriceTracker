"""Tests for Myntra product parser with mock HTML pages."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.parsers.myntra_product_parser import MyntraProductParser


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _product() -> Product:
    return Product(
        marketplace="Myntra",
        product_id="98765",
        name="Test Myntra Product",
        url="https://www.myntra.com/test?p=98765",
    )


def _make_page(
    html: str = "",
    url: str = "https://www.myntra.com/test?p=98765",
    title: str = "Test Product | Myntra",
) -> MagicMock:
    """Create a mock Playwright Page."""
    page = MagicMock()
    page.url = url
    page.title.return_value = title
    page.locator.return_value.count.return_value = 0
    page.locator.return_value.first.inner_text.return_value = html
    page.locator.return_value.first.is_visible.return_value = True
    page.locator.return_value.first.get_attribute.return_value = None
    return page


# ---------------------------------------------------------------------------
# Price extraction
# ---------------------------------------------------------------------------


class TestMyntraPriceExtraction:
    """Tests for Myntra price parsing."""

    def test_price_from_json_ld(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "799",
                "lowPrice": "799",
                "highPrice": "1299",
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
        assert snapshot.selling_price == 799.0

    def test_price_from_selectors(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 0
            elif "pdp-price-mrp" in selector:
                mock.count.return_value = 1
                mock.first.inner_text.return_value = "₹799"
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.selling_price == 799.0

    def test_price_none_when_no_sources(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()
        page.locator.return_value.count.return_value = 0

        snapshot = parser.parse(page, _product())
        assert snapshot.selling_price is None


# ---------------------------------------------------------------------------
# MRP extraction
# ---------------------------------------------------------------------------


class TestMyntraMrpExtraction:
    """Tests for Myntra MRP parsing."""

    def test_mrp_from_json_ld(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "799",
                "highPrice": "1299",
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
        assert snapshot.mrp == 1299.0

    def test_mrp_from_strikethrough_selector(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if selector == 'script[type="application/ld+json"]':
                mock.count.return_value = 0
            elif "pdp-price-strike" in selector:
                mock.count.return_value = 1
                mock.first.inner_text.return_value = "₹1,299"
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.mrp == 1299.0


# ---------------------------------------------------------------------------
# Stock status
# ---------------------------------------------------------------------------


class TestMyntraStockStatus:
    """Tests for Myntra stock detection."""

    def test_in_stock_from_add_to_bag(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if "pdp-add-to-bag" in selector or "pdp-add" in selector:
                mock.count.return_value = 1
                mock.first.is_visible.return_value = True
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator

        snapshot = parser.parse(page, _product())
        assert snapshot.stock_status == StockStatus.IN_STOCK

    def test_out_of_stock_from_text(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        def mock_locator(selector):
            mock = MagicMock()
            if "pdp-out-of-stock" in selector:
                mock.count.return_value = 1
                mock.first.inner_text.return_value = "Out of Stock"
            else:
                mock.count.return_value = 0
            return mock

        page.locator.side_effect = mock_locator
        page.locator.return_value.inner_text.return_value = "This product is out of stock"

        snapshot = parser.parse(page, _product())
        assert snapshot.stock_status == StockStatus.OUT_OF_STOCK


# ---------------------------------------------------------------------------
# Page guards
# ---------------------------------------------------------------------------


class TestMyntraPageGuards:
    """Tests for Myntra page guard logic."""

    def test_captcha_raises(self) -> None:
        parser = MyntraProductParser()
        page = _make_page(url="https://www.myntra.com/captcha")

        with pytest.raises(ValueError, match="Captcha"):
            parser.parse(page, _product())

    def test_404_raises(self) -> None:
        parser = MyntraProductParser()
        page = _make_page(title="Page Not Found")

        with pytest.raises(ValueError, match="Page not found"):
            parser.parse(page, _product())


# ---------------------------------------------------------------------------
# Discount computation
# ---------------------------------------------------------------------------


class TestMyntraDiscount:
    """Tests for Myntra discount calculation."""

    def test_discount_computed(self) -> None:
        parser = MyntraProductParser()
        page = _make_page()

        json_ld = {
            "@type": "Product",
            "offers": {
                "@type": "Offer",
                "price": "799",
                "highPrice": "1299",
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
