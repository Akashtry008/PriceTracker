"""Unit tests for the MarketplaceFactory."""

from __future__ import annotations

import pytest

from src.discovery.amazon_discovery import AmazonDiscoveryEngine
from src.discovery.flipkart_discovery import FlipkartDiscoveryEngine
from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.marketplace.base_scraper import BaseMarketplaceScraper
from src.marketplace.marketplace_enum import Marketplace
from src.marketplace.marketplace_factory import MarketplaceFactory
from src.scrapers.amazon_scraper import AmazonScraper
from src.scrapers.flipkart_scraper import FlipkartScraper


class TestMarketplaceFactoryDiscovery:
    """Verify factory returns correct discovery engine classes."""

    def test_amazon_returns_amazon_engine(self) -> None:
        cls = MarketplaceFactory.get_discovery_class(Marketplace.AMAZON)
        assert cls is AmazonDiscoveryEngine

    def test_flipkart_returns_flipkart_engine(self) -> None:
        cls = MarketplaceFactory.get_discovery_class(Marketplace.FLIPKART)
        assert cls is FlipkartDiscoveryEngine

    def test_all_engines_extend_base(self) -> None:
        for marketplace in Marketplace:
            try:
                cls = MarketplaceFactory.get_discovery_class(marketplace)
                assert issubclass(cls, BaseDiscoveryEngine)
            except NotImplementedError:
                pass

    def test_unimplemented_marketplace_raises(self) -> None:
        """All marketplaces now have stub implementations."""
        cls = MarketplaceFactory.get_discovery_class(Marketplace.NYKAA)
        assert issubclass(cls, BaseDiscoveryEngine)


class TestMarketplaceFactoryScraper:
    """Verify factory returns correct scraper classes."""

    def test_amazon_returns_amazon_scraper(self) -> None:
        cls = MarketplaceFactory.get_scraper_class(Marketplace.AMAZON)
        assert cls is AmazonScraper

    def test_flipkart_returns_flipkart_scraper(self) -> None:
        cls = MarketplaceFactory.get_scraper_class(Marketplace.FLIPKART)
        assert cls is FlipkartScraper

    def test_all_scrapers_extend_base(self) -> None:
        for marketplace in Marketplace:
            try:
                cls = MarketplaceFactory.get_scraper_class(marketplace)
                assert issubclass(cls, BaseMarketplaceScraper)
            except NotImplementedError:
                pass

    def test_unimplemented_marketplace_raises(self) -> None:
        """All marketplaces now have stub implementations."""
        cls = MarketplaceFactory.get_scraper_class(Marketplace.NYKAA)
        assert issubclass(cls, BaseMarketplaceScraper)


class TestSupportedMarketplaces:
    """Verify the supported marketplaces list."""

    def test_amazon_is_supported(self) -> None:
        supported = MarketplaceFactory.supported_marketplaces()
        assert Marketplace.AMAZON in supported

    def test_flipkart_is_supported(self) -> None:
        supported = MarketplaceFactory.supported_marketplaces()
        assert Marketplace.FLIPKART in supported

    def test_nykaa_is_supported(self) -> None:
        supported = MarketplaceFactory.supported_marketplaces()
        assert Marketplace.NYKAA in supported
