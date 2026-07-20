"""CSV/JSON export for change events."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from loguru import logger

from src.models.change_event import ChangeEvent


class ChangeEventExporter:
    """Writes ChangeEvent records to CSV and JSON for debugging.

    Contains zero business logic — only serialization.
    """

    EXPORT_COLUMNS = [
        "event_id",
        "run_id",
        "sku",
        "event_type",
        "old_value",
        "new_value",
        "marketplace",
        "severity",
        "created_at",
    ]

    @staticmethod
    def save_events(
        events: list[ChangeEvent],
        csv_path: Path,
        json_path: Path,
    ) -> None:
        """Persist change events to CSV and JSON files.

        Args:
            events: List of ChangeEvent records to export.
            csv_path: Destination path for CSV output.
            json_path: Destination path for JSON output.
        """
        if not events:
            logger.warning("No change events to export.")
            return

        csv_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)

        records = [event.to_export_dict() for event in events]
        dataframe = pd.DataFrame(records)
        dataframe = dataframe.reindex(columns=ChangeEventExporter.EXPORT_COLUMNS)

        dataframe.to_csv(csv_path, index=False, encoding="utf-8")
        dataframe.to_json(json_path, orient="records", indent=2, force_ascii=False)

        logger.info("Saved {} change events -> {}", len(events), csv_path)
        logger.info("Saved {} change events -> {}", len(events), json_path)
