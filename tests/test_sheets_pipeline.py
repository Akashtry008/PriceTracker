"""Unit tests for SheetsPipeline."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.pipeline_run import PipelineRun, RunStatus
from src.pipeline.sheets_pipeline import SheetsPipeline
from src.sheets.sheets_exporter import SheetsExporter
from src.storage.migrations import run_migrations
from src.storage.repositories.change_event_repository import ChangeEventRepository
from src.storage.repositories.normalized_product_repository import (
    NormalizedProductRepository,
)
from src.storage.repositories.pipeline_run_repository import PipelineRunRepository
from src.storage.repositories.snapshot_repository import SnapshotRepository
from src.storage.sqlite_client import SQLiteClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ref(marketplace: str = "Amazon", price: float = 499.0, in_stock: bool = True) -> MarketplaceRef:
    return MarketplaceRef(
        marketplace=marketplace,
        product_id=f"ID_{marketplace[:3].upper()}",
        product_url=f"https://{marketplace.lower()}.in/p/1",
        selling_price=price,
        in_stock=in_stock,
    )


def _product(sku: str = "DT-SUN", refs: list[MarketplaceRef] | None = None) -> NormalizedProduct:
    return NormalizedProduct(
        sku=sku,
        canonical_name="Dermatouch Sunscreen",
        brand="Dermatouch",
        marketplaces=refs or [_ref()],
    )


def _event(sku: str = "DT-SUN", run_id: int = 1) -> ChangeEvent:
    return ChangeEvent(
        sku=sku,
        run_id=run_id,
        event_type=EventType.PRICE_DROP,
        severity=Severity.MEDIUM,
        previous_value="599",
        current_value="499",
        message="Price dropped",
        marketplace="Amazon",
    )


def _populate_db(db_path: str | Path) -> None:
    """Insert a product, run, and event into the DB."""
    with SQLiteClient(db_path) as client:
        run_migrations(client)

        norm_repo = NormalizedProductRepository(client)
        snap_repo = SnapshotRepository(client)
        run_repo = PipelineRunRepository(client)
        event_repo = ChangeEventRepository(client)

        # Create a completed pipeline run first (required for events FK)
        run = PipelineRun(
            status=RunStatus.COMPLETED,
            marketplaces_processed=1,
            products_discovered=1,
            snapshots_scraped=1,
            normalized_products=1,
        )
        run_id = run_repo.create(run)

        # Insert product
        p = _product()
        norm_repo.insert_batch(run_id=run_id, products=[p])

        # Insert snapshot using upsert_from_products (populates SKU)
        snap_repo.upsert_from_products(run_id=run_id, products=[p])

        # Insert event
        ev = _event(run_id=run_id)
        event_repo.insert_batch(run_id=run_id, events=[ev])


# ---------------------------------------------------------------------------
# SheetsPipeline._load_data
# ---------------------------------------------------------------------------


class TestLoadData:
    """Tests for SheetsPipeline._load_data()."""

    def test_loads_products_from_db(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        _populate_db(db_path)
        pipeline = SheetsPipeline(db_path, "creds.json")

        products, events = pipeline._load_data()

        assert len(products) == 1
        assert products[0].sku == "DT-SUN"

    def test_loads_events_from_db(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        _populate_db(db_path)
        pipeline = SheetsPipeline(db_path, "creds.json")

        products, events = pipeline._load_data()

        assert len(events) == 1

    def test_empty_db_returns_empty(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        pipeline = SheetsPipeline(db_path, "creds.json")

        products, events = pipeline._load_data()

        assert products == []
        assert events == []


# ---------------------------------------------------------------------------
# SheetsPipeline.run
# ---------------------------------------------------------------------------


class TestSheetsPipelineRun:
    """Tests for SheetsPipeline.run()."""

    @patch("src.pipeline.sheets_pipeline.get_gspread_client")
    @patch("src.pipeline.sheets_pipeline.SheetsClient")
    @patch("src.pipeline.sheets_pipeline.SheetsExporter")
    def test_run_calls_exporter_export_all(
        self,
        mock_exporter_cls: MagicMock,
        mock_client_cls: MagicMock,
        mock_get_auth: MagicMock,
    ) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        _populate_db(db_path)

        mock_exporter = MagicMock(spec=SheetsExporter)
        mock_exporter.export_all.return_value = "https://sheets.google.com/d/abc"
        mock_exporter_cls.return_value = mock_exporter

        pipeline = SheetsPipeline(db_path, "creds.json")
        url = pipeline.run()

        assert url == "https://sheets.google.com/d/abc"
        mock_exporter.export_all.assert_called_once()

    @patch("src.pipeline.sheets_pipeline.get_gspread_client")
    @patch("src.pipeline.sheets_pipeline.SheetsClient")
    @patch("src.pipeline.sheets_pipeline.SheetsExporter")
    def test_run_passes_folder_id_to_exporter(
        self,
        mock_exporter_cls: MagicMock,
        mock_client_cls: MagicMock,
        mock_get_auth: MagicMock,
    ) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        _populate_db(db_path)

        mock_exporter = MagicMock(spec=SheetsExporter)
        mock_exporter.export_all.return_value = "https://sheets.google.com/d/xyz"
        mock_exporter_cls.return_value = mock_exporter

        pipeline = SheetsPipeline(db_path, "creds.json", spreadsheet_title="Test", folder_id="fid99")
        pipeline.run()

        call_kwargs = mock_exporter.export_all.call_args[1]
        assert call_kwargs["spreadsheet_title"] == "Test"
        assert call_kwargs["folder_id"] == "fid99"

    @patch("src.pipeline.sheets_pipeline.get_gspread_client")
    @patch("src.pipeline.sheets_pipeline.SheetsClient")
    @patch("src.pipeline.sheets_pipeline.SheetsExporter")
    def test_run_empty_db(
        self,
        mock_exporter_cls: MagicMock,
        mock_client_cls: MagicMock,
        mock_get_auth: MagicMock,
    ) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        mock_exporter = MagicMock(spec=SheetsExporter)
        mock_exporter.export_all.return_value = "https://sheets.google.com/d/empty"
        mock_exporter_cls.return_value = mock_exporter

        pipeline = SheetsPipeline(db_path, "creds.json")
        url = pipeline.run()

        assert url == "https://sheets.google.com/d/empty"
        _, kwargs = mock_exporter.export_all.call_args
        assert kwargs["products"] == []
        assert kwargs["events"] == []
