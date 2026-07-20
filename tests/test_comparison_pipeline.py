"""Integration test for ComparisonPipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.pipeline.comparison_pipeline import ComparisonPipeline
from src.services.change_detector import ChangeDetectorConfig


def _product(sku: str, price: float = 500.0, in_stock: bool = True) -> NormalizedProduct:
    return NormalizedProduct(
        sku=sku,
        canonical_name=f"Product {sku}",
        brand="TestBrand",
        marketplaces=[
            MarketplaceRef(
                marketplace="Amazon",
                product_id=f"AMZ_{sku}",
                product_url=f"https://amazon.in/dp/{sku}",
                selling_price=price,
                in_stock=in_stock,
            )
        ],
    )


class TestComparisonPipeline:
    """Integration tests for ComparisonPipeline.run()."""

    def test_baseline_run_no_events(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        pipeline = ComparisonPipeline(db_path=db)
        products = [_product("SKU1"), _product("SKU2")]
        events = pipeline.run(products)
        assert events == []

    def test_second_run_generates_events(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        config = ChangeDetectorConfig(price_change_threshold=5.0)
        pipeline = ComparisonPipeline(db_path=db, config=config)

        # Run 1: baseline
        pipeline.run([_product("SKU1", 500.0), _product("SKU2", 300.0)])

        # Run 2: prices changed
        events = pipeline.run([
            _product("SKU1", 400.0),
            _product("SKU2", 300.0),
        ])
        assert len(events) > 0

    def test_new_product_detected(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        config = ChangeDetectorConfig()
        pipeline = ComparisonPipeline(db_path=db, config=config)

        pipeline.run([_product("SKU1")])
        events = pipeline.run([_product("SKU1"), _product("SKU2")])
        new_events = [e for e in events if e.event_type.value == "NEW_PRODUCT"]
        assert len(new_events) == 1

    def test_stock_change_detected(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        config = ChangeDetectorConfig()
        pipeline = ComparisonPipeline(db_path=db, config=config)

        pipeline.run([_product("SKU1", in_stock=True)])
        events = pipeline.run([_product("SKU1", in_stock=False)])
        oos = [e for e in events if e.event_type.value == "OUT_OF_STOCK"]
        assert len(oos) == 1

    def test_csv_json_export(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        config = ChangeDetectorConfig(price_change_threshold=5.0)
        pipeline = ComparisonPipeline(db_path=db, config=config)

        pipeline.run([_product("SKU1", 500.0)])
        events = pipeline.run(
            [_product("SKU1", 400.0)],
            csv_path=tmp_path / "events.csv",
            json_path=tmp_path / "events.json",
        )
        if events:
            assert (tmp_path / "events.csv").exists()
            assert (tmp_path / "events.json").exists()

    def test_empty_products_no_crash(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        pipeline = ComparisonPipeline(db_path=db)
        events = pipeline.run([])
        assert events == []
