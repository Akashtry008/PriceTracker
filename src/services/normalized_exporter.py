"""Persistence layer for normalized product records."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from loguru import logger

from src.models.normalized_product import NormalizedProduct


class NormalizedExporter:
    """Writes NormalizedProduct records to CSV and JSON formats.

    Follows the same export pattern as ``SnapshotExporter`` but operates
    on normalized product data. Contains zero business logic.
    """

    EXPORT_COLUMNS = [
        "sku",
        "canonical_name",
        "brand",
        "size",
        "variant",
        "category",
        "marketplaces",
        "product_ids",
        "product_urls",
        "prices",
        "in_stock",
        "confidence",
        "normalized_at",
    ]

    @staticmethod
    def save_normalized(
        products: list[NormalizedProduct],
        csv_path: Path,
        json_path: Path,
    ) -> None:
        """Persist normalized products to CSV and JSON files.

        Args:
            products: List of NormalizedProduct records to export.
            csv_path: Destination path for CSV output.
            json_path: Destination path for JSON output.
        """
        if not products:
            logger.warning("No normalized products to export.")
            return

        csv_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)

        records = [product.to_export_dict() for product in products]
        dataframe = pd.DataFrame(records)
        dataframe = dataframe.reindex(columns=NormalizedExporter.EXPORT_COLUMNS)

        dataframe.to_csv(csv_path, index=False, encoding="utf-8")
        dataframe.to_json(json_path, orient="records", indent=2, force_ascii=False)

        logger.info("Saved {} normalized products -> {}", len(products), csv_path)
        logger.info("Saved {} normalized products -> {}", len(products), json_path)
