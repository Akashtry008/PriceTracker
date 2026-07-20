"""Tests for MarketplaceFactory with all registered marketplaces."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.marketplace.base_scraper import BaseMarketplaceScraper
from src.marketplace.marketplace_enum import Marketplace
from src.marketplace.marketplace_factory import MarketplaceFactory

# All stubs raise NotImplementedError
STUB_MARKETPLACES = [
    Marketplace.JIOMART,
    Marketplace.BLINKIT,
    Marketplace.ZEPTO,
    Marketplace.FIRSTCRY,
    Marketplace.FLIPKART_MINUTES,
]

IMPLEMENTED_MARKETPLACES = [
    Marketplace.AMAZON,
    Marketplace.FLIPKART,
    Marketplace.NYKAA,
    Marketplace.MYNTRA,
]


# ---------------------------------------------------------------------------
# MarketplaceEnum
# ---------------------------------------------------------------------------


class TestMarketplaceEnum:
    """Tests for Marketplace enum completeness."""

    def test_all_nine_marketplaces_exist(self) -> None:
        values = [m.value for m in Marketplace]
        assert len(values) == 9
        assert "Amazon" in values
        assert "Flipkart" in values
        assert "Nykaa" in values
        assert "Myntra" in values
        assert "JioMart" in values
        assert "FirstCry" in values
        assert "Blinkit" in values
        assert "Zepto" in values
        assert "FlipkartMinutes" in values

    def test_is_string_enum(self) -> None:
        assert isinstance(Marketplace.AMAZON, str)
        assert Marketplace.AMAZON == "Amazon"


# ---------------------------------------------------------------------------
# Factory — Discovery engines
# ---------------------------------------------------------------------------


class TestFactoryDiscovery:
    """Tests for MarketplaceFactory discovery engine routing."""

    @pytest.mark.parametrize("mp", IMPLEMENTED_MARKETPLACES)
    def test_implemented_marketplaces_return_engine(self, mp: Marketplace) -> None:
        cls = MarketplaceFactory.get_discovery_class(mp)
        assert issubclass(cls, BaseDiscoveryEngine)

    @pytest.mark.parametrize("mp", STUB_MARKETPLACES)
    def test_stub_marketplaces_return_engine(self, mp: Marketplace) -> None:
        cls = MarketplaceFactory.get_discovery_class(mp)
        assert issubclass(cls, BaseDiscoveryEngine)

    def test_create_engine_returns_instance(self) -> None:
        page = MagicMock()
        settings = MagicMock()
        engine = MarketplaceFactory.create_discovery_engine(
            Marketplace.NYKAA, page, settings
        )
        assert isinstance(engine, BaseDiscoveryEngine)
        assert engine.marketplace_name == "Nykaa"

    def test_create_myntra_engine(self) -> None:
        page = MagicMock()
        settings = MagicMock()
        engine = MarketplaceFactory.create_discovery_engine(
            Marketplace.MYNTRA, page, settings
        )
        assert isinstance(engine, BaseDiscoveryEngine)
        assert engine.marketplace_name == "Myntra"


# ---------------------------------------------------------------------------
# Factory — Scrapers
# ---------------------------------------------------------------------------


class TestFactoryScraper:
    """Tests for MarketplaceFactory scraper routing."""

    @pytest.mark.parametrize("mp", IMPLEMENTED_MARKETPLACES)
    def test_implemented_marketplaces_return_scraper(self, mp: Marketplace) -> None:
        cls = MarketplaceFactory.get_scraper_class(mp)
        assert issubclass(cls, BaseMarketplaceScraper)

    @pytest.mark.parametrize("mp", STUB_MARKETPLACES)
    def test_stub_marketplaces_return_scraper(self, mp: Marketplace) -> None:
        cls = MarketplaceFactory.get_scraper_class(mp)
        assert issubclass(cls, BaseMarketplaceScraper)

    def test_create_scraper_returns_instance(self) -> None:
        page = MagicMock()
        settings = MagicMock()
        scraper = MarketplaceFactory.create_scraper(
            Marketplace.NYKAA, page, settings
        )
        assert isinstance(scraper, BaseMarketplaceScraper)

    def test_create_myntra_scraper(self) -> None:
        page = MagicMock()
        settings = MagicMock()
        scraper = MarketplaceFactory.create_scraper(
            Marketplace.MYNTRA, page, settings
        )
        assert isinstance(scraper, BaseMarketplaceScraper)


# ---------------------------------------------------------------------------
# Factory — supported_marketplaces
# ---------------------------------------------------------------------------


class TestSupportedMarketplaces:
    """Tests for supported_marketplaces()."""

    def test_returns_all_nine(self) -> None:
        supported = MarketplaceFactory.supported_marketplaces()
        assert len(supported) == 9

    def test_includes_new_marketplaces(self) -> None:
        supported = MarketplaceFactory.supported_marketplaces()
        supported_values = [m.value for m in supported]
        assert "Nykaa" in supported_values
        assert "Myntra" in supported_values
        assert "JioMart" in supported_values
        assert "Blinkit" in supported_values
        assert "Zepto" in supported_values
        assert "FirstCry" in supported_values
        assert "FlipkartMinutes" in supported_values
