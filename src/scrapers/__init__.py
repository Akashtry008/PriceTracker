"""Marketplace-specific scrapers."""

from src.scrapers.amazon_scraper import AmazonScraper
from src.scrapers.flipkart_scraper import FlipkartScraper
from src.scrapers.nykaa_scraper import NykaaScraper
from src.scrapers.myntra_scraper import MyntraScraper

__all__ = [
    "AmazonScraper",
    "FlipkartScraper",
    "NykaaScraper",
    "MyntraScraper",
]
