"""Supported marketplace identifiers."""

from __future__ import annotations

from enum import StrEnum


class Marketplace(StrEnum):
    """Enumeration of all supported e-commerce marketplaces.

    Each value is the canonical identifier used throughout the pipeline
    for file naming, logging, and API routing.
    """

    AMAZON = "Amazon"
    FLIPKART = "Flipkart"
    NYKAA = "Nykaa"
    MYNTRA = "Myntra"
    JIOMART = "JioMart"
    FIRSTCRY = "FirstCry"
    BLINKIT = "Blinkit"
    ZEPTO = "Zepto"
    FLIPKART_MINUTES = "FlipkartMinutes"
