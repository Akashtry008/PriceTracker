"""Persistence layer for product price and stock snapshots."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from loguru import logger

from src.models.product_snapshot import ProductSnapshot


class SnapshotExporter:
    """Writes ``ProductSnapshot`` records to CSV and JSON formats.

    Follows the same export pattern as ``ProductFileHandler`` but operates
    on snapshot data. Contains zero business logic — only serialization.
    """

    EXPORT_COLUMNS = [
        "marketplace",
        "product_id",
        "product_name",
        "product_url",
        "selling_price",
        "mrp",
        "discount_percent",
        "stock_status",
        "currency",
        "scraped_at",
    ]

    @staticmethod
    def save_snapshots(
        snapshots: list[ProductSnapshot],
        csv_path: Path,
        json_path: Path,
    ) -> None:
        """Persist snapshots to CSV and JSON files.

        Args:
            snapshots: List of snapshot records to export.
            csv_path: Destination path for CSV output.
            json_path: Destination path for JSON output.
        """
        if not snapshots:
            logger.warning("No snapshots to export.")
            return

        csv_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)

        records = [snapshot.to_export_dict() for snapshot in snapshots]
        dataframe = pd.DataFrame(records)
        dataframe = dataframe.reindex(columns=SnapshotExporter.EXPORT_COLUMNS)

        dataframe.to_csv(csv_path, index=False, encoding="utf-8")
        dataframe.to_json(json_path, orient="records", indent=2, force_ascii=False)

        logger.info("Saved {} snapshots -> {}", len(snapshots), csv_path)
        logger.info("Saved {} snapshots -> {}", len(snapshots), json_path)
