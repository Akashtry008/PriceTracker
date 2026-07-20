"""Marketplace-specific page parsers."""

from src.parsers.amazon_product_parser import AmazonProductParser
from src.parsers.flipkart_product_parser import FlipkartProductParser
from src.parsers.nykaa_product_parser import NykaaProductParser
from src.parsers.myntra_product_parser import MyntraProductParser

__all__ = [
    "AmazonProductParser",
    "FlipkartProductParser",
    "NykaaProductParser",
    "MyntraProductParser",
]
