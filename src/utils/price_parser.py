"""Marketplace-agnostic price parsing and discount computation.

Extracted from ``AmazonProductParser`` to eliminate duplication across
marketplace parsers. All Indian Rupee price formatting conventions
(``₹1,499``, ``Rs. 1499``, ``1499.00``) are handled here.
"""

from __future__ import annotations

import re

_PRICE_RE = re.compile(r"[\d,]+(?:\.\d+)?")
_CURRENCY_SYMBOL_RE = re.compile(r"[₹$]|Rs\.?")
_WHITESPACE_RE = re.compile(r"\s+")


def parse_price_string(raw: str) -> float | None:
    """Parse a price string like ``₹1,499`` or ``Rs. 299.00`` into a float.

    Handles:
        - Currency symbols (₹, $, Rs.)
        - Commas as thousand separators
        - Decimal fractions
        - Embedded whitespace

    Args:
        raw: Raw price text from the DOM.

    Returns:
        Parsed float or ``None`` if no numeric value found.
    """
    cleaned = _CURRENCY_SYMBOL_RE.sub("", raw).strip()
    cleaned = _WHITESPACE_RE.sub("", cleaned)

    match = _PRICE_RE.search(cleaned)
    if not match:
        return None

    try:
        return float(match.group().replace(",", ""))
    except (ValueError, AttributeError):
        return None


def compute_discount(
    selling_price: float | None, mrp: float | None
) -> float | None:
    """Compute discount percentage from selling price and MRP.

    Returns ``None`` if discount cannot be computed (missing values,
    MRP equals selling price, or MRP less than selling price).

    Args:
        selling_price: Current selling price.
        mrp: Maximum retail price.

    Returns:
        Discount percentage rounded to 2 decimal places, or ``None``.
    """
    if selling_price is None or mrp is None:
        return None

    if mrp <= 0 or mrp <= selling_price:
        return None

    discount = ((mrp - selling_price) / mrp) * 100
    return round(discount, 2)
