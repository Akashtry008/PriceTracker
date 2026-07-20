"""Unit tests for marketplace abstract base classes."""

from __future__ import annotations

import pytest

from src.marketplace.base_discovery import BaseDiscoveryEngine
from src.marketplace.base_scraper import BaseMarketplaceScraper
from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot


class TestBaseDiscoveryEngine:
    """Verify BaseDiscoveryEngine cannot be instantiated directly."""

    def test_cannot_instantiate_directly(self) -> None:
        with pytest.raises(TypeError):
            BaseDiscoveryEngine()  # type: ignore[abstract]

    def test_subclass_must_implement_discover(self) -> None:
        class IncompleteEngine(BaseDiscoveryEngine):
            @property
            def marketplace_name(self) -> str:
                return "Test"

        with pytest.raises(TypeError):
            IncompleteEngine()  # type: ignore[abstract]

    def test_subclass_must_implement_marketplace_name(self) -> None:
        class IncompleteEngine(BaseDiscoveryEngine):
            def discover(self) -> list[Product]:
                return []

        with pytest.raises(TypeError):
            IncompleteEngine()  # type: ignore[abstract]

    def test_complete_subclass_can_instantiate(self) -> None:
        class CompleteEngine(BaseDiscoveryEngine):
            @property
            def marketplace_name(self) -> str:
                return "Test"

            def discover(self) -> list[Product]:
                return []

        engine = CompleteEngine()
        assert engine.marketplace_name == "Test"
        assert engine.discover() == []


class TestBaseMarketplaceScraper:
    """Verify BaseMarketplaceScraper cannot be instantiated directly."""

    def test_cannot_instantiate_directly(self) -> None:
        with pytest.raises(TypeError):
            BaseMarketplaceScraper()  # type: ignore[abstract]

    def test_subclass_must_implement_scrape(self) -> None:
        class IncompleteScraper(BaseMarketplaceScraper):
            pass

        with pytest.raises(TypeError):
            IncompleteScraper()  # type: ignore[abstract]

    def test_complete_subclass_can_instantiate(self) -> None:
        class CompleteScraper(BaseMarketplaceScraper):
            def scrape(self, products: list[Product]) -> list[ProductSnapshot]:
                return []

        scraper = CompleteScraper()
        assert scraper.scrape([]) == []
