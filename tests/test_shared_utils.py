"""Unit tests for shared utility modules (price_parser, stock_classifier)."""

from __future__ import annotations

import pytest

from src.models.product_snapshot import StockStatus
from src.utils.price_parser import compute_discount, parse_price_string
from src.utils.stock_classifier import classify_stock_status


# ---------------------------------------------------------------------------
# Price parser tests
# ---------------------------------------------------------------------------


class TestParsePriceString:
    """Verify parse_price_string handles all Indian Rupee formats."""

    def test_plain_number(self) -> None:
        assert parse_price_string("499") == 499.0

    def test_with_commas(self) -> None:
        assert parse_price_string("19,999") == 19999.0

    def test_with_rupee_symbol(self) -> None:
        assert parse_price_string("₹499") == 499.0

    def test_with_symbol_and_commas(self) -> None:
        assert parse_price_string("₹1,499") == 1499.0

    def test_with_spaces(self) -> None:
        assert parse_price_string("₹ 299.00") == 299.0

    def test_with_rs_prefix(self) -> None:
        assert parse_price_string("Rs. 1,499") == 1499.0

    def test_with_dollar(self) -> None:
        assert parse_price_string("$29.99") == 29.99

    def test_empty_string(self) -> None:
        assert parse_price_string("") is None

    def test_no_digits(self) -> None:
        assert parse_price_string("N/A") is None

    def test_decimal_price(self) -> None:
        assert parse_price_string("499.99") == 499.99

    def test_large_price(self) -> None:
        assert parse_price_string("₹1,49,999") == 149999.0


# ---------------------------------------------------------------------------
# Compute discount tests
# ---------------------------------------------------------------------------


class TestComputeDiscount:
    """Verify discount percentage computation."""

    def test_normal_discount(self) -> None:
        assert compute_discount(399, 999) == 60.06

    def test_no_discount_when_equal(self) -> None:
        assert compute_discount(499, 499) is None

    def test_no_discount_when_mrp_less(self) -> None:
        assert compute_discount(699, 499) is None

    def test_no_discount_when_no_mrp(self) -> None:
        assert compute_discount(499, None) is None

    def test_no_discount_when_no_price(self) -> None:
        assert compute_discount(None, 999) is None

    def test_no_discount_when_mrp_zero(self) -> None:
        assert compute_discount(499, 0) is None

    def test_high_discount(self) -> None:
        result = compute_discount(100, 1000)
        assert result == 90.0


# ---------------------------------------------------------------------------
# Stock classifier tests
# ---------------------------------------------------------------------------


class TestClassifyStockStatus:
    """Verify stock status classification from raw text."""

    def test_in_stock(self) -> None:
        assert classify_stock_status("In Stock.") == StockStatus.IN_STOCK

    def test_in_stock_lowercase(self) -> None:
        assert classify_stock_status("in stock") == StockStatus.IN_STOCK

    def test_out_of_stock(self) -> None:
        assert classify_stock_status("Out of Stock.") == StockStatus.OUT_OF_STOCK

    def test_currently_unavailable(self) -> None:
        assert classify_stock_status("Currently unavailable.") == StockStatus.OUT_OF_STOCK

    def test_temporarily_unavailable(self) -> None:
        assert classify_stock_status("Temporarily unavailable.") == StockStatus.OUT_OF_STOCK

    def test_unknown_text(self) -> None:
        assert classify_stock_status("Limited time deal") == StockStatus.UNKNOWN

    def test_empty_string(self) -> None:
        assert classify_stock_status("") == StockStatus.UNKNOWN
