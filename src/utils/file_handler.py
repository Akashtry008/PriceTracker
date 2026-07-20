"""Persistence layer for discovered product catalogs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from loguru import logger

from src.models.product import Product


class ProductFileHandler:
    """Writes product catalogs to CSV and JSON formats."""

    @staticmethod
    def deduplicate_products(products: list[Product]) -> list[Product]:
        """Remove duplicate products using marketplace, product_id, and URL.

        Args:
            products: Raw list of discovered products, possibly with duplicates.

        Returns:
            Deduplicated list preserving first-seen order.
        """
        seen: set[tuple[str, str, str]] = set()
        unique: list[Product] = []

        for product in products:
            key = product.dedupe_key()
            if key in seen:
                logger.debug(
                    "Skipping duplicate: {} ({})",
                    product.name,
                    product.product_id,
                )
                continue
            seen.add(key)
            unique.append(product)

        removed = len(products) - len(unique)
        if removed:
            logger.info("Removed {} duplicate product(s)", removed)

        return unique

    @staticmethod
    def save_products(
        products: list[Product],
        csv_path: Path,
        json_path: Path,
    ) -> None:
        """Persist products to CSV and JSON files.

        Args:
            products: Deduplicated product list to export.
            csv_path: Destination path for CSV output.
            json_path: Destination path for JSON output.
        """
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)

        records = [product.to_export_dict() for product in products]
        dataframe = pd.DataFrame(records)

        column_order = [
            "marketplace",
            "product_name",
            "asin",
            "product_url",
            "image_url",
            "discovered_at",
        ]
        dataframe = dataframe.reindex(columns=column_order)

        dataframe.to_csv(csv_path, index=False, encoding="utf-8")
        dataframe.to_json(json_path, orient="records", indent=2, force_ascii=False)

        logger.info("Saved {} -> {}", len(products), csv_path)
        logger.info("Saved {} -> {}", len(products), json_path)
