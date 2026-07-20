"""Unit tests for ComparisonEngine, ChangeDetector, and BaselineManager."""

from __future__ import annotations

import pytest

from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.pipeline_run import PipelineRun
from src.services.baseline_manager import BaselineManager
from src.services.change_detector import ChangeDetector, ChangeDetectorConfig
from src.services.comparison_engine import ComparisonEngine
from src.storage.migrations import run_migrations
from src.storage.repositories.pipeline_run_repository import PipelineRunRepository
from src.storage.sqlite_client import SQLiteClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _product(
    sku: str = "DT-SUN",
    refs: list[MarketplaceRef] | None = None,
) -> NormalizedProduct:
    return NormalizedProduct(
        sku=sku,
        canonical_name="Dermatouch Sunscreen",
        brand="Dermatouch",
        marketplaces=refs or [],
    )


def _ref(mp: str = "Amazon", price: float = 500.0, in_stock: bool = True) -> MarketplaceRef:
    return MarketplaceRef(
        marketplace=mp,
        product_id=f"ID_{mp}",
        product_url=f"https://{mp.lower()}.in/p/1",
        selling_price=price,
        in_stock=in_stock,
    )


# ---------------------------------------------------------------------------
# ComparisonEngine
# ---------------------------------------------------------------------------


class TestComparisonEngine:
    """Tests for ComparisonEngine.compare()."""

    def setup_method(self) -> None:
        self.engine = ComparisonEngine()

    def test_new_product_detected(self) -> None:
        curr = {"SKU1": _product("SKU1")}
        result = self.engine.compare(curr, {})
        assert len(result.new_products) == 1
        assert result.products[0].is_new

    def test_removed_product_detected(self) -> None:
        prev = {"SKU1": _product("SKU1")}
        result = self.engine.compare({}, prev)
        assert len(result.removed_products) == 1
        assert result.products[0].is_removed

    def test_price_drop_detected(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 400.0)])}
        result = self.engine.compare(curr, prev)
        diff = result.products[0].marketplace_diffs[0]
        assert diff.price_change_pct == -20.0

    def test_price_increase_detected(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 400.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        result = self.engine.compare(curr, prev)
        diff = result.products[0].marketplace_diffs[0]
        assert diff.price_change_pct == 25.0

    def test_stock_change_detected(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, True)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, False)])}
        result = self.engine.compare(curr, prev)
        diff = result.products[0].marketplace_diffs[0]
        assert diff.stock_changed is True
        assert diff.new_in_stock is False

    def test_best_price_changed(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 600.0)])}
        result = self.engine.compare(curr, prev)
        assert result.products[0].best_price_changed is True

    def test_no_change(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        result = self.engine.compare(curr, prev)
        assert len(result.new_products) == 0
        assert len(result.removed_products) == 0
        assert result.products[0].best_price_changed is False

    def test_empty_comparison(self) -> None:
        result = self.engine.compare({}, {})
        assert len(result.products) == 0

    def test_cross_marketplace_gap(self) -> None:
        prev = {
            "SKU1": _product("SKU1", [
                _ref("Amazon", 500.0),
                _ref("Flipkart", 510.0),
            ])
        }
        curr = {
            "SKU1": _product("SKU1", [
                _ref("Amazon", 400.0),
                _ref("Flipkart", 600.0),
            ])
        }
        result = self.engine.compare(curr, prev)
        assert len(result.products[0].marketplace_diffs) == 2


# ---------------------------------------------------------------------------
# ChangeDetector
# ---------------------------------------------------------------------------


class TestChangeDetector:
    """Tests for ChangeDetector.detect()."""

    def setup_method(self) -> None:
        self.engine = ComparisonEngine()
        self.config = ChangeDetectorConfig(
            price_change_threshold=10.0,
            marketplace_gap_threshold=15.0,
        )
        self.detector = ChangeDetector(self.config)

    def test_price_drop_generates_event(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 400.0)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        price_drops = [e for e in events if e.event_type.value == "PRICE_DROP"]
        assert len(price_drops) == 1

    def test_price_increase_generates_event(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 400.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        increases = [e for e in events if e.event_type.value == "PRICE_INCREASE"]
        assert len(increases) == 1

    def test_no_event_below_threshold(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 460.0)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        price_events = [
            e for e in events
            if e.event_type.value in ("PRICE_DROP", "PRICE_INCREASE")
        ]
        assert len(price_events) == 0

    def test_out_of_stock_event(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, True)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, False)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        oos = [e for e in events if e.event_type.value == "OUT_OF_STOCK"]
        assert len(oos) == 1
        assert oos[0].severity.value == "CRITICAL"

    def test_back_in_stock_event(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, False)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0, True)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        back = [e for e in events if e.event_type.value == "BACK_IN_STOCK"]
        assert len(back) == 1
        assert back[0].severity.value == "MEDIUM"

    def test_new_product_event(self) -> None:
        curr = {"SKU1": _product("SKU1")}
        comparison = self.engine.compare(curr, {})
        events = self.detector.detect(comparison, run_id=1)
        new_events = [e for e in events if e.event_type.value == "NEW_PRODUCT"]
        assert len(new_events) == 1
        assert new_events[0].severity.value == "LOW"

    def test_removed_product_event(self) -> None:
        prev = {"SKU1": _product("SKU1")}
        comparison = self.engine.compare({}, prev)
        events = self.detector.detect(comparison, run_id=1)
        removed = [e for e in events if e.event_type.value == "REMOVED_PRODUCT"]
        assert len(removed) == 1
        assert removed[0].severity.value == "HIGH"

    def test_marketplace_gap_event(self) -> None:
        prev = {
            "SKU1": _product("SKU1", [
                _ref("Amazon", 500.0),
                _ref("Flipkart", 510.0),
            ])
        }
        curr = {
            "SKU1": _product("SKU1", [
                _ref("Amazon", 400.0),
                _ref("Flipkart", 600.0),
            ])
        }
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        gaps = [e for e in events if e.event_type.value == "MARKETPLACE_PRICE_GAP"]
        assert len(gaps) == 1

    def test_best_price_changed_event(self) -> None:
        prev = {"SKU1": _product("SKU1", [_ref("Amazon", 500.0)])}
        curr = {"SKU1": _product("SKU1", [_ref("Amazon", 600.0)])}
        comparison = self.engine.compare(curr, prev)
        events = self.detector.detect(comparison, run_id=1)
        bp = [e for e in events if e.event_type.value == "BEST_PRICE_CHANGED"]
        assert len(bp) == 1

    def test_severity_classification(self) -> None:
        detector = ChangeDetector(ChangeDetectorConfig())
        assert detector._classify_severity(3.0).value == "LOW"
        assert detector._classify_severity(10.0).value == "MEDIUM"
        assert detector._classify_severity(20.0).value == "HIGH"
        assert detector._classify_severity(30.0).value == "CRITICAL"


# ---------------------------------------------------------------------------
# BaselineManager
# ---------------------------------------------------------------------------


class TestBaselineManager:
    """Tests for BaselineManager."""

    def _setup_client(self) -> SQLiteClient:
        c = SQLiteClient(":memory:")
        run_migrations(c)
        return c

    def test_is_baseline_when_no_runs(self) -> None:
        c = self._setup_client()
        repo = PipelineRunRepository(c)
        mgr = BaselineManager(repo)
        assert mgr.is_baseline() is True
        assert mgr.should_generate_events() is False
        c.close()

    def test_not_baseline_after_completed_run(self) -> None:
        c = self._setup_client()
        repo = PipelineRunRepository(c)
        run = PipelineRun(marketplaces_processed=1)
        rid = repo.create(run)
        run.id = rid
        run.mark_completed()
        repo.update(run)

        mgr = BaselineManager(repo)
        assert mgr.is_baseline() is False
        assert mgr.should_generate_events() is True
        c.close()

    def test_get_previous_run_id(self) -> None:
        c = self._setup_client()
        repo = PipelineRunRepository(c)
        run = PipelineRun()
        rid = repo.create(run)
        run.id = rid
        run.mark_completed()
        repo.update(run)

        mgr = BaselineManager(repo)
        assert mgr.get_previous_run_id() == rid
        c.close()

    def test_get_previous_run_id_none_when_empty(self) -> None:
        c = self._setup_client()
        repo = PipelineRunRepository(c)
        mgr = BaselineManager(repo)
        assert mgr.get_previous_run_id() is None
        c.close()
