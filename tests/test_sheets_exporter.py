"""Unit tests for SheetsExporter."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, PropertyMock, patch

import pytest

from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.sheets.sheets_client import SheetsClient
from src.sheets.sheets_exporter import SheetsExporter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ref(
    marketplace: str = "Amazon",
    price: float = 499.0,
    in_stock: bool = True,
) -> MarketplaceRef:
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


def _event(
    sku: str = "DT-SUN",
    event_type: EventType = EventType.PRICE_DROP,
    severity: Severity = Severity.MEDIUM,
    run_id: int = 1,
) -> ChangeEvent:
    return ChangeEvent(
        sku=sku,
        run_id=run_id,
        event_type=event_type,
        severity=severity,
        previous_value="599",
        current_value="499",
        message="Price dropped",
        marketplace="Amazon",
    )


def _mock_sheets_client() -> MagicMock:
    mock = MagicMock(spec=SheetsClient)
    spreadsheet = MagicMock()
    spreadsheet.url = "https://docs.google.com/spreadsheets/d/mock"
    mock.open_or_create_spreadsheet.return_value = spreadsheet
    mock.get_or_create_worksheet.return_value = MagicMock()
    mock.get_spreadsheet_url.return_value = "https://docs.google.com/spreadsheets/d/mock"
    return mock


# ---------------------------------------------------------------------------
# SheetsExporter — export_products
# ---------------------------------------------------------------------------


class TestExportProducts:
    """Tests for SheetsExporter.export_products()."""

    def test_returns_empty_for_no_products(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        result = exporter.export_products([])

        assert result == ""
        mock_client.open_or_create_spreadsheet.assert_not_called()

    def test_calls_open_or_create_spreadsheet(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)
        products = [_product()]

        exporter.export_products(products, spreadsheet_title="MySheet", folder_id="fid123")

        mock_client.open_or_create_spreadsheet.assert_called_once_with("MySheet", "fid123", spreadsheet_url=None)

    def test_creates_products_worksheet(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_products([_product()])

        mock_client.get_or_create_worksheet.assert_called_once()
        args = mock_client.get_or_create_worksheet.call_args
        assert args[0][1] == "Products"

    def test_clears_then_updates_worksheet(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)
        ws = mock_client.get_or_create_worksheet.return_value

        exporter.export_products([_product(), _product(sku="DT-SPF")])

        mock_client.clear_worksheet.assert_called_once_with(ws)
        mock_client.update_worksheet.assert_called_once()
        data = mock_client.update_worksheet.call_args[0][1]
        assert len(data) == 3  # header + 2 products

    def test_applies_header_format_and_column_widths(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_products([_product()])

        mock_client.format_worksheet.assert_called_once()
        mock_client.set_column_widths.assert_called_once()

    def test_returns_spreadsheet_url(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        url = exporter.export_products([_product()])

        assert url == "https://docs.google.com/spreadsheets/d/mock"


# ---------------------------------------------------------------------------
# SheetsExporter — export_events
# ---------------------------------------------------------------------------


class TestExportEvents:
    """Tests for SheetsExporter.export_events()."""

    def test_returns_empty_for_no_events(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        result = exporter.export_events([])

        assert result == ""

    def test_creates_events_worksheet(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_events([_event()])

        args = mock_client.get_or_create_worksheet.call_args
        assert args[0][1] == "Change Events"

    def test_writes_header_plus_event_rows(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_events([_event(), _event(event_type=EventType.PRICE_INCREASE)])

        data = mock_client.update_worksheet.call_args[0][1]
        assert len(data) == 3  # header + 2 events

    def test_applies_severity_format(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_events([_event()])

        mock_client.format_worksheet.assert_called()


# ---------------------------------------------------------------------------
# SheetsExporter — export_summary
# ---------------------------------------------------------------------------


class TestExportSummary:
    """Tests for SheetsExporter.export_summary()."""

    def test_creates_summary_worksheet(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_summary([], [], run_id=1)

        args = mock_client.get_or_create_worksheet.call_args
        assert args[0][1] == "Summary"

    def test_writes_metric_and_value_columns(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)
        products = [_product(), _product(sku="DT-SPF")]
        events = [_event()]

        exporter.export_summary(products, events, run_id=5)

        data = mock_client.update_worksheet.call_args[0][1]
        assert data[0] == ["Metric", "Value"]
        assert ["Run ID", "5"] in data
        assert ["Total Products", "2"] in data
        assert ["Total Events", "1"] in data


# ---------------------------------------------------------------------------
# SheetsExporter — export_all
# ---------------------------------------------------------------------------


class TestExportAll:
    """Tests for SheetsExporter.export_all()."""

    def test_returns_spreadsheet_url(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        url = exporter.export_all([], [], spreadsheet_title="Test")

        assert url == "https://docs.google.com/spreadsheets/d/mock"

    def test_creates_three_worksheets(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_all([_product()], [_event()])

        assert mock_client.get_or_create_worksheet.call_count == 3

    def test_clears_all_three_worksheets(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_all([_product()], [_event()])

        assert mock_client.clear_worksheet.call_count == 3

    def test_empty_data_still_writes_summary(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_all([], [])

        assert mock_client.get_or_create_worksheet.call_count == 3

    def test_passes_folder_id(self) -> None:
        mock_client = _mock_sheets_client()
        exporter = SheetsExporter(mock_client)

        exporter.export_all([], [], folder_id="folder_123")

        mock_client.open_or_create_spreadsheet.assert_called_once_with(
            "PriceTracker Dashboard", "folder_123", spreadsheet_url=None
        )
