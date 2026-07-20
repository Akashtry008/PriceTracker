"""Unit tests for SheetsClient."""

from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock, patch

import pytest

from src.sheets.sheets_client import SheetsClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_gspread() -> MagicMock:
    """Create a mock gspread.Client."""
    return MagicMock()


def _mock_spreadsheet() -> MagicMock:
    """Create a mock gspread.Spreadsheet."""
    ss = MagicMock()
    type(ss).url = PropertyMock(return_value="https://docs.google.com/spreadsheets/d/abc123")
    return ss


def _mock_worksheet(title: str = "Sheet1") -> MagicMock:
    """Create a mock gspread.Worksheet."""
    ws = MagicMock()
    type(ws).title = PropertyMock(return_value=title)
    return ws


# ---------------------------------------------------------------------------
# SheetsClient.open_or_create_spreadsheet
# ---------------------------------------------------------------------------


class TestOpenOrCreateSpreadsheet:
    """Tests for SheetsClient.open_or_create_spreadsheet()."""

    def test_opens_existing(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)

        result = client.open_or_create_spreadsheet("MySheet")

        gspread.open.assert_called_once_with("MySheet")
        assert result == gspread.open.return_value

    def test_creates_new_when_open_fails(self) -> None:
        gspread = _mock_gspread()
        gspread.open.side_effect = Exception("not found")
        client = SheetsClient(gspread)

        result = client.open_or_create_spreadsheet("NewSheet")

        gspread.create.assert_called_once_with("NewSheet")
        assert result == gspread.create.return_value

    def test_creates_in_folder_when_specified(self) -> None:
        gspread = _mock_gspread()
        gspread.open.side_effect = Exception("not found")
        client = SheetsClient(gspread)

        client.open_or_create_spreadsheet("NewSheet", folder_id="folder_abc")

        gspread.create.assert_called_once_with("NewSheet", folder_id="folder_abc")


# ---------------------------------------------------------------------------
# SheetsClient.get_or_create_worksheet
# ---------------------------------------------------------------------------


class TestGetOrCreateWorksheet:
    """Tests for SheetsClient.get_or_create_worksheet()."""

    def test_gets_existing_worksheet(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ss = _mock_spreadsheet()

        result = client.get_or_create_worksheet(ss, "Products")

        ss.worksheet.assert_called_once_with("Products")
        assert result == ss.worksheet.return_value

    def test_creates_new_when_not_found(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ss = _mock_spreadsheet()
        ss.worksheet.side_effect = Exception("not found")

        result = client.get_or_create_worksheet(ss, "NewTab")

        ss.add_worksheet.assert_called_once_with(title="NewTab", rows=1000, cols=26)
        assert result == ss.add_worksheet.return_value

    def test_custom_dimensions(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ss = _mock_spreadsheet()
        ss.worksheet.side_effect = Exception("not found")

        client.get_or_create_worksheet(ss, "Tab", rows=500, cols=10)

        ss.add_worksheet.assert_called_once_with(title="Tab", rows=500, cols=10)


# ---------------------------------------------------------------------------
# SheetsClient.clear_worksheet
# ---------------------------------------------------------------------------


class TestClearWorksheet:
    """Tests for SheetsClient.clear_worksheet()."""

    def test_calls_clear(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()

        client.clear_worksheet(ws)

        ws.clear.assert_called_once()


# ---------------------------------------------------------------------------
# SheetsClient.update_worksheet
# ---------------------------------------------------------------------------


class TestUpdateWorksheet:
    """Tests for SheetsClient.update_worksheet()."""

    def test_calls_update_with_data(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()
        data = [["A", "B"], ["1", "2"]]

        client.update_worksheet(ws, data)

        ws.update.assert_called_once_with("A1", data)

    def test_noop_for_empty_data(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()

        client.update_worksheet(ws, [])

        ws.update.assert_not_called()

    def test_custom_start_cell(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()
        data = [["X"]]

        client.update_worksheet(ws, data, start_cell="B5")

        ws.update.assert_called_once_with("B5", data)


# ---------------------------------------------------------------------------
# SheetsClient.format_worksheet
# ---------------------------------------------------------------------------


class TestFormatWorksheet:
    """Tests for SheetsClient.format_worksheet()."""

    def test_calls_batch_format(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()
        fmts = [{"range": "A1:A1", "bold": True}]

        client.format_worksheet(ws, fmts)

        ws.batch_format.assert_called_once()
        call_args = ws.batch_format.call_args[0][0]
        assert call_args[0]["range"] == "A1:A1"
        assert call_args[0]["format"]["bold"] is True

    def test_noop_for_empty_formats(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()

        client.format_worksheet(ws, [])

        ws.batch_format.assert_not_called()


# ---------------------------------------------------------------------------
# SheetsClient.set_column_widths
# ---------------------------------------------------------------------------


class TestSetColumnWidths:
    """Tests for SheetsClient.set_column_widths()."""

    def test_does_not_raise(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ws = _mock_worksheet()

        client.set_column_widths(ws, {1: 100, 3: 200})


# ---------------------------------------------------------------------------
# SheetsClient.get_spreadsheet_url
# ---------------------------------------------------------------------------


class TestGetSpreadsheetUrl:
    """Tests for SheetsClient.get_spreadsheet_url()."""

    def test_returns_url(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ss = _mock_spreadsheet()

        url = client.get_spreadsheet_url(ss)

        assert url == "https://docs.google.com/spreadsheets/d/abc123"


# ---------------------------------------------------------------------------
# SheetsClient.share_with_email
# ---------------------------------------------------------------------------


class TestShareWithEmail:
    """Tests for SheetsClient.share_with_email()."""

    def test_shares_with_email(self) -> None:
        gspread = _mock_gspread()
        client = SheetsClient(gspread)
        ss = _mock_spreadsheet()

        client.share_with_email(ss, "test@example.com", role="writer")

        ss.share.assert_called_once_with("test@example.com", perm_type="user", role="writer")
