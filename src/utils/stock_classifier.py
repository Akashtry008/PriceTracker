"""Marketplace-agnostic stock status classification.

Extracted from ``AmazonProductParser`` to share across marketplace
parsers. Classifies raw availability text into the normalized
``StockStatus`` enum.
"""

from __future__ import annotations

import re

from src.models.product_snapshot import StockStatus

_OUT_OF_STOCK_PATTERNS = re.compile(
    r"out\s+of\s+stock|currently\s+unavailable|temporarily\s+unavailable",
    re.IGNORECASE,
)

_IN_STOCK_PATTERN = re.compile(r"in\s+stock", re.IGNORECASE)

_WHITESPACE_RE = re.compile(r"\s+")


def classify_stock_status(text: str) -> StockStatus:
    """Classify raw availability text into a normalized ``StockStatus``.

    Args:
        text: Raw availability text from the DOM (e.g. ``"In Stock."``,
            ``"Currently unavailable."``).

    Returns:
        Normalized ``StockStatus`` enum value.
    """
    normalized = _WHITESPACE_RE.sub(" ", text.strip()).lower()

    if _OUT_OF_STOCK_PATTERNS.search(normalized):
        return StockStatus.OUT_OF_STOCK

    if _IN_STOCK_PATTERN.search(normalized):
        return StockStatus.IN_STOCK

    return StockStatus.UNKNOWN
