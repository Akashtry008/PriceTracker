"""Reusable pipeline that reads from SQLite and writes to Google Sheets.

Reads the latest normalized products and change events from the database,
then exports them to a Google Spreadsheet with formatting.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.models.change_event import ChangeEvent
from src.models.normalized_product import NormalizedProduct
from src.sheets.google_auth import get_gspread_client
from src.sheets.sheets_client import SheetsClient
from src.sheets.sheets_exporter import SheetsExporter
from src.storage.migrations import run_migrations
from src.storage.repositories.change_event_repository import ChangeEventRepository
from src.storage.repositories.normalized_product_repository import (
    NormalizedProductRepository,
)
from src.storage.repositories.snapshot_repository import SnapshotRepository
from src.storage.sqlite_client import SQLiteClient


class SheetsPipeline:
    """End-to-end pipeline: SQLite → Google Sheets.

    Reads latest data from the database, loads marketplace refs,
    and exports to a formatted Google Spreadsheet.

    Args:
        db_path: Path to the SQLite database file.
        credentials_path: Path to Google service account JSON.
        spreadsheet_title: Title for the Google Spreadsheet.
        spreadsheet_url: Optional Google Sheets URL to open directly.
        folder_id: Optional Google Drive folder ID.
    """

    def __init__(
        self,
        db_path: str | Path,
        credentials_path: str | Path,
        spreadsheet_title: str = "PriceTracker Dashboard",
        spreadsheet_url: str | None = None,
        folder_id: str | None = None,
    ) -> None:
        self._db_path = db_path
        self._credentials_path = credentials_path
        self._spreadsheet_title = spreadsheet_title
        self._spreadsheet_url = spreadsheet_url
        self._folder_id = folder_id

    def run(self) -> str:
        """Execute the full sheets export pipeline.

        Returns:
            URL of the Google Spreadsheet.
        """
        logger.info("Starting Google Sheets export pipeline...")

        products, events = self._load_data()
        url = self._export_to_sheets(products, events)

        logger.info("Sheets pipeline complete: {}", url)
        return url

    def _load_data(self) -> tuple[list[NormalizedProduct], list[ChangeEvent]]:
        """Load latest products and events from SQLite.

        Returns:
            Tuple of (products, events).
        """
        with SQLiteClient(self._db_path) as client:
            run_migrations(client)

            norm_repo = NormalizedProductRepository(client)
            snap_repo = SnapshotRepository(client)
            event_repo = ChangeEventRepository(client)

            latest_by_sku = norm_repo.get_latest_by_sku()
            products = list(latest_by_sku.values())

            for p in products:
                refs_by_sku = snap_repo.get_latest_by_sku()
                p.marketplaces = refs_by_sku.get(p.sku, [])

            if products:
                run_id = products[0].normalized_at.timestamp()
            else:
                run_id = None

            events: list[ChangeEvent] = []
            if products:
                from src.storage.repositories.pipeline_run_repository import (
                    PipelineRunRepository,
                )

                run_repo = PipelineRunRepository(client)
                latest_run = run_repo.get_latest_completed()
                if latest_run and latest_run.id is not None:
                    events = event_repo.get_by_run(latest_run.id)

            logger.info(
                "Loaded {} products and {} events from SQLite.",
                len(products),
                len(events),
            )

        return products, events

    def _export_to_sheets(
        self,
        products: list[NormalizedProduct],
        events: list[ChangeEvent],
    ) -> str:
        """Authenticate and export to Google Sheets.

        Args:
            products: NormalizedProduct records.
            events: ChangeEvent records.

        Returns:
            Spreadsheet URL.
        """
        gspread_client = get_gspread_client(self._credentials_path)
        sheets_client = SheetsClient(gspread_client)
        exporter = SheetsExporter(sheets_client)

        return exporter.export_all(
            products=products,
            events=events,
            spreadsheet_title=self._spreadsheet_title,
            folder_id=self._folder_id,
            spreadsheet_url=self._spreadsheet_url,
        )
