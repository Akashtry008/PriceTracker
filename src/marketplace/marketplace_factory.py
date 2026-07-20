"""Factory for instantiating marketplace-specific discovery and scraper classes.

Uses lazy imports so that adding a new marketplace never increases startup
cost for existing marketplaces. The factory is the single routing point —
``run_marketplace.py`` and any future orchestration layer call into it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger

from src.marketplace.marketplace_enum import Marketplace

if TYPE_CHECKING:
    from playwright.sync_api import Page

    from config.settings import Settings
    from src.marketplace.base_discovery import BaseDiscoveryEngine
    from src.marketplace.base_scraper import BaseMarketplaceScraper


class MarketplaceFactory:
    """Routes ``Marketplace`` enum values to their concrete implementations.

    All methods are class-level (no instantiation required). Import costs
    are deferred until the marketplace is actually requested.
    """

    # ------------------------------------------------------------------
    # Discovery engines
    # ------------------------------------------------------------------

    @classmethod
    def get_discovery_class(
        cls, marketplace: Marketplace
    ) -> type[BaseDiscoveryEngine]:
        """Return the discovery engine class for the given marketplace.

        Args:
            marketplace: Target marketplace enum value.

        Returns:
            Concrete ``BaseDiscoveryEngine`` subclass.

        Raises:
            NotImplementedError: If the marketplace has no discovery engine.
        """
        if marketplace == Marketplace.AMAZON:
            from src.discovery.amazon_discovery import AmazonDiscoveryEngine

            return AmazonDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.FLIPKART:
            from src.discovery.flipkart_discovery import FlipkartDiscoveryEngine

            return FlipkartDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.NYKAA:
            from src.discovery.nykaa_discovery import NykaaDiscoveryEngine

            return NykaaDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.MYNTRA:
            from src.discovery.myntra_discovery import MyntraDiscoveryEngine

            return MyntraDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.JIOMART:
            from src.discovery.jiomart_discovery import JioMartDiscoveryEngine

            return JioMartDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.BLINKIT:
            from src.discovery.blinkit_discovery import BlinkitDiscoveryEngine

            return BlinkitDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.ZEPTO:
            from src.discovery.zepto_discovery import ZeptoDiscoveryEngine

            return ZeptoDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.FIRSTCRY:
            from src.discovery.firstcry_discovery import FirstCryDiscoveryEngine

            return FirstCryDiscoveryEngine  # type: ignore[return-value]

        if marketplace == Marketplace.FLIPKART_MINUTES:
            from src.discovery.flipkart_minutes_discovery import (
                FlipkartMinutesDiscoveryEngine,
            )

            return FlipkartMinutesDiscoveryEngine  # type: ignore[return-value]

        raise NotImplementedError(
            f"Discovery engine not implemented for {marketplace.value}"
        )

    @classmethod
    def create_discovery_engine(
        cls,
        marketplace: Marketplace,
        page: Page,
        settings: Settings,
    ) -> BaseDiscoveryEngine:
        """Instantiate a discovery engine for the given marketplace.

        Args:
            marketplace: Target marketplace.
            page: Active Playwright page from ``BrowserManager``.
            settings: Application configuration.

        Returns:
            Initialized discovery engine ready to call ``.discover()``.
        """
        engine_class = cls.get_discovery_class(marketplace)
        logger.debug("Created {} discovery engine", marketplace.value)
        return engine_class(page, settings)

    # ------------------------------------------------------------------
    # Scrapers
    # ------------------------------------------------------------------

    @classmethod
    def get_scraper_class(
        cls, marketplace: Marketplace
    ) -> type[BaseMarketplaceScraper]:
        """Return the scraper class for the given marketplace.

        Args:
            marketplace: Target marketplace enum value.

        Returns:
            Concrete ``BaseMarketplaceScraper`` subclass.

        Raises:
            NotImplementedError: If the marketplace has no scraper.
        """
        if marketplace == Marketplace.AMAZON:
            from src.scrapers.amazon_scraper import AmazonScraper

            return AmazonScraper  # type: ignore[return-value]

        if marketplace == Marketplace.FLIPKART:
            from src.scrapers.flipkart_scraper import FlipkartScraper

            return FlipkartScraper  # type: ignore[return-value]

        if marketplace == Marketplace.NYKAA:
            from src.scrapers.nykaa_scraper import NykaaScraper

            return NykaaScraper  # type: ignore[return-value]

        if marketplace == Marketplace.MYNTRA:
            from src.scrapers.myntra_scraper import MyntraScraper

            return MyntraScraper  # type: ignore[return-value]

        if marketplace == Marketplace.JIOMART:
            from src.scrapers.jiomart_scraper import JioMartScraper

            return JioMartScraper  # type: ignore[return-value]

        if marketplace == Marketplace.BLINKIT:
            from src.scrapers.blinkit_scraper import BlinkitScraper

            return BlinkitScraper  # type: ignore[return-value]

        if marketplace == Marketplace.ZEPTO:
            from src.scrapers.zepto_scraper import ZeptoScraper

            return ZeptoScraper  # type: ignore[return-value]

        if marketplace == Marketplace.FIRSTCRY:
            from src.scrapers.firstcry_scraper import FirstCryScraper

            return FirstCryScraper  # type: ignore[return-value]

        if marketplace == Marketplace.FLIPKART_MINUTES:
            from src.scrapers.flipkart_minutes_scraper import (
                FlipkartMinutesScraper,
            )

            return FlipkartMinutesScraper  # type: ignore[return-value]

        raise NotImplementedError(
            f"Scraper not implemented for {marketplace.value}"
        )

    @classmethod
    def create_scraper(
        cls,
        marketplace: Marketplace,
        page: Page,
        settings: Settings,
    ) -> BaseMarketplaceScraper:
        """Instantiate a scraper for the given marketplace.

        Args:
            marketplace: Target marketplace.
            page: Active Playwright page from ``BrowserManager``.
            settings: Application configuration.

        Returns:
            Initialized scraper ready to call ``.scrape()``.
        """
        scraper_class = cls.get_scraper_class(marketplace)
        logger.debug("Created {} scraper", marketplace.value)
        return scraper_class(page, settings)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @classmethod
    def supported_marketplaces(cls) -> list[Marketplace]:
        """Return all marketplaces that have both a discovery engine and scraper."""
        supported: list[Marketplace] = []
        for marketplace in Marketplace:
            try:
                cls.get_discovery_class(marketplace)
                cls.get_scraper_class(marketplace)
                supported.append(marketplace)
            except NotImplementedError:
                continue
        return supported
