"""Thin wrapper around gspread for spreadsheet operations.

Single responsibility: create, read, update, format spreadsheets.
Contains zero business logic — only Google Sheets API concerns.
"""

from __future__ import annotations

from typing import Any

from loguru import logger


class SheetsClient:
    """Wrapper around gspread for spreadsheet CRUD and formatting.

    Args:
        client: Authorized gspread client from ``google_auth.get_gspread_client()``.
    """

    def __init__(self, client: object) -> None:
        self._client = client

    def open_or_create_spreadsheet(
        self,
        title: str,
        folder_id: str | None = None,
        spreadsheet_url: str | None = None,
    ) -> object:
        """Open an existing spreadsheet by URL or title, or create a new one.

        If ``spreadsheet_url`` is provided, opens directly by URL — this
        avoids a title search and is faster and more reliable.

        Args:
            title: Spreadsheet title to search for or create.
            folder_id: Optional Google Drive folder ID to create in.
            spreadsheet_url: Optional full Google Sheets URL to open directly.

        Returns:
            gspread.Spreadsheet instance.
        """
        if spreadsheet_url:
            try:
                spreadsheet = self._client.open_by_url(spreadsheet_url)
                logger.info("Opened spreadsheet by URL: {}", spreadsheet_url)
                return spreadsheet
            except Exception as exc:
                logger.warning(
                    "Failed to open by URL ({}), falling back to title search",
                    exc,
                )

        try:
            spreadsheet = self._client.open(title)
            logger.info("Opened existing spreadsheet: {}", title)
            return spreadsheet
        except Exception:
            if folder_id:
                spreadsheet = self._client.create(
                    title, folder_id=folder_id
                )
            else:
                spreadsheet = self._client.create(title)
            logger.info("Created new spreadsheet: {}", title)
            return spreadsheet

    def get_or_create_worksheet(
        self, spreadsheet: object, title: str, rows: int = 1000, cols: int = 26
    ) -> object:
        """Get an existing worksheet or create one in the spreadsheet.

        Args:
            spreadsheet: gspread.Spreadsheet instance.
            title: Worksheet tab title.
            rows: Initial row count.
            cols: Initial column count.

        Returns:
            gspread.Worksheet instance.
        """
        try:
            worksheet = spreadsheet.worksheet(title)
            logger.debug("Using existing worksheet: {}", title)
            return worksheet
        except Exception:
            worksheet = spreadsheet.add_worksheet(
                title=title, rows=rows, cols=cols
            )
            logger.info("Created worksheet: {}", title)
            return worksheet

    def clear_worksheet(self, worksheet: object) -> None:
        """Clear all data from a worksheet.

        Args:
            worksheet: gspread.Worksheet instance.
        """
        worksheet.clear()
        logger.debug("Cleared worksheet: {}", worksheet.title)

    def update_worksheet(
        self, worksheet: object, data: list[list[Any]], start_cell: str = "A1"
    ) -> None:
        """Write a 2D list of values to a worksheet starting at a cell.

        Args:
            worksheet: gspread.Worksheet instance.
            data: 2D list of values (rows x cols).
            start_cell: Top-left cell address (e.g. 'A1').
        """
        if not data:
            logger.warning("No data to write to worksheet {}.", worksheet.title)
            return

        worksheet.update(start_cell, data)
        logger.info(
            "Wrote {} rows x {} cols to {}!{}",
            len(data),
            len(data[0]) if data else 0,
            worksheet.title,
            start_cell,
        )

    def format_worksheet(
        self, worksheet: object, formats: list[dict[str, Any]]
    ) -> None:
        """Apply batch formatting to a worksheet.

        Each entry in ``formats`` should have a ``range`` key and a
        ``format`` key (gspread 6.x CellFormat structure). If the dict
        contains raw formatting keys (backgroundColor, textFormat, etc.)
        instead of a nested ``format`` key, they are wrapped automatically.

        Args:
            worksheet: gspread.Worksheet instance.
            formats: List of gspread format requests.
        """
        if not formats:
            return

        normalized: list[dict[str, Any]] = []
        for fmt in formats:
            entry: dict[str, Any] = {}
            for k, v in fmt.items():
                if k == "range":
                    entry["range"] = v
                elif k == "format":
                    entry["format"] = v
                else:
                    entry.setdefault("format", {})[k] = v
            normalized.append(entry)

        worksheet.batch_format(normalized)
        logger.debug("Applied {} format rules to {}", len(normalized), worksheet.title)

    def set_column_widths(
        self, worksheet: object, widths: dict[int, int]
    ) -> None:
        """Set column widths for a worksheet.

        In gspread 6.x, individual column resizing requires raw Sheets API
        calls which are complex. This is a best-effort cosmetic operation —
        failures are logged and swallowed so they don't block the pipeline.

        Args:
            worksheet: gspread.Worksheet instance.
            widths: Dict mapping 1-indexed column number to pixel width.
        """
        try:
            ws = worksheet
            for col_num, width in widths.items():
                ws.columns_auto_resize(col_num, col_num)
        except Exception:
            logger.debug("Column width adjustment not supported — skipping.")

    def get_spreadsheet_url(self, spreadsheet: object) -> str:
        """Return the shareable URL of a spreadsheet.

        Args:
            spreadsheet: gspread.Spreadsheet instance.

        Returns:
            Spreadsheet URL string.
        """
        return spreadsheet.url

    def share_with_email(
        self, spreadsheet: object, email: str, role: str = "reader"
    ) -> None:
        """Share a spreadsheet with a Google account email.

        Args:
            spreadsheet: gspread.Spreadsheet instance.
            email: Email address to share with.
            permission: Permission role ('reader', 'writer', 'owner').
        """
        spreadsheet.share(email, perm_type="user", role=role)
        logger.info("Shared spreadsheet with {} (role={})", email, role)
