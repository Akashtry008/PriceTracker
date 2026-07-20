"""Repository for normalized_products table."""

from __future__ import annotations

from datetime import datetime

from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.storage.sqlite_client import SQLiteClient


class NormalizedProductRepository:
    """SQL-only repository for normalized_products CRUD operations.

    Args:
        client: Active SQLiteClient connection.
    """

    def __init__(self, client: SQLiteClient) -> None:
        self._client = client

    def insert_batch(
        self, run_id: int, products: list[NormalizedProduct]
    ) -> None:
        """Bulk-insert normalized products for a given run.

        Args:
            run_id: Pipeline run ID.
            products: List of NormalizedProduct records.
        """
        if not products:
            return

        self._client.executemany(
            """INSERT INTO normalized_products
               (run_id, sku, canonical_name, brand, category, size, variant,
                confidence, normalized_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    run_id,
                    p.sku,
                    p.canonical_name,
                    p.brand,
                    p.category,
                    p.size,
                    p.variant,
                    p.confidence,
                    p.normalized_at.isoformat(),
                )
                for p in products
            ],
        )
        self._client.commit()

    def get_by_run(self, run_id: int) -> list[NormalizedProduct]:
        """Fetch all normalized products for a specific run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            List of NormalizedProduct records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM normalized_products WHERE run_id = ?",
            (run_id,),
        )
        return [self._row_to_model(row) for row in rows]

    def get_latest_by_sku(self) -> dict[str, NormalizedProduct]:
        """Fetch the most recent normalized product for each SKU.

        Useful for comparison — returns the latest version of every
        product across all runs.

        Returns:
            Dict mapping SKU to its most recent NormalizedProduct.
        """
        rows = self._client.fetchall(
            """SELECT * FROM normalized_products
               WHERE id IN (
                   SELECT MAX(id) FROM normalized_products GROUP BY sku
               )"""
        )
        return {row["sku"]: self._row_to_model(row) for row in rows}

    def count_by_run(self, run_id: int) -> int:
        """Return the count of normalized products for a run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            Number of normalized products.
        """
        row = self._client.fetchone(
            "SELECT COUNT(*) as c FROM normalized_products WHERE run_id = ?",
            (run_id,),
        )
        return int(row["c"]) if row else 0

    @staticmethod
    def _row_to_model(row: object) -> NormalizedProduct:
        """Map a database row to a NormalizedProduct model.

        Note: MarketplaceRef data is stored in the product_snapshots
        table and linked by SKU. This returns the product-level fields only.

        Args:
            row: sqlite3.Row from a SELECT query.

        Returns:
            NormalizedProduct (marketplaces list empty — loaded separately).
        """
        return NormalizedProduct(
            sku=row["sku"],
            canonical_name=row["canonical_name"],
            brand=row["brand"],
            category=row["category"],
            size=row["size"],
            variant=row["variant"],
            confidence=row["confidence"],
            normalized_at=datetime.fromisoformat(row["normalized_at"]),
            marketplaces=[],
        )
