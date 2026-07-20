"""Repository for product_snapshots table."""

from __future__ import annotations

from datetime import datetime

from src.models.normalized_product import MarketplaceRef
from src.storage.sqlite_client import SQLiteClient


class SnapshotRepository:
    """SQL-only repository for product_snapshots CRUD operations.

    Stores per-marketplace listing data linked to normalized products.

    Args:
        client: Active SQLiteClient connection.
    """

    def __init__(self, client: SQLiteClient) -> None:
        self._client = client

    def insert_batch(
        self, run_id: int, refs: list[MarketplaceRef]
    ) -> None:
        """Bulk-insert marketplace snapshot refs for a run.

        Args:
            run_id: Pipeline run ID.
            refs: List of MarketplaceRef records.
        """
        if not refs:
            return

        self._client.executemany(
            """INSERT INTO product_snapshots
               (run_id, sku, marketplace, product_id, product_url,
                price, mrp, discount, stock, currency, scraped_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    run_id,
                    "",  # sku — populated by upsert_from_products
                    ref.marketplace,
                    ref.product_id,
                    ref.product_url,
                    ref.selling_price,
                    None,  # mrp — not in MarketplaceRef
                    None,  # discount — not in MarketplaceRef
                    "IN_STOCK" if ref.in_stock else "OUT_OF_STOCK",
                    ref.currency,
                    datetime.now().isoformat(),
                )
                for ref in refs
            ],
        )
        self._client.commit()

    def upsert_from_products(
        self, run_id: int, products: list[object]
    ) -> None:
        """Insert marketplace snapshots from NormalizedProduct list.

        Links each MarketplaceRef to its parent SKU.

        Args:
            run_id: Pipeline run ID.
            products: List of NormalizedProduct objects (must have .sku
                and .marketplaces attributes).
        """
        rows: list[tuple] = []
        for product in products:
            for ref in product.marketplaces:
                rows.append(
                    (
                        run_id,
                        product.sku,
                        ref.marketplace,
                        ref.product_id,
                        ref.product_url,
                        ref.selling_price,
                        None,
                        None,
                        "IN_STOCK" if ref.in_stock else "OUT_OF_STOCK",
                        ref.currency,
                        datetime.now().isoformat(),
                    )
                )

        if not rows:
            return

        self._client.executemany(
            """INSERT INTO product_snapshots
               (run_id, sku, marketplace, product_id, product_url,
                price, mrp, discount, stock, currency, scraped_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        self._client.commit()

    def get_by_run(self, run_id: int) -> list[MarketplaceRef]:
        """Fetch all marketplace snapshots for a specific run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            List of MarketplaceRef records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM product_snapshots WHERE run_id = ?",
            (run_id,),
        )
        return [self._row_to_ref(row) for row in rows]

    def get_by_sku_and_run(
        self, run_id: int, sku: str
    ) -> list[MarketplaceRef]:
        """Fetch marketplace snapshots for a specific SKU in a run.

        Args:
            run_id: Pipeline run ID.
            sku: Product SKU.

        Returns:
            List of MarketplaceRef records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM product_snapshots WHERE run_id = ? AND sku = ?",
            (run_id, sku),
        )
        return [self._row_to_ref(row) for row in rows]

    def get_latest_by_sku(self) -> dict[str, list[MarketplaceRef]]:
        """Fetch the most recent marketplace snapshots for each SKU.

        Returns:
            Dict mapping SKU to list of MarketplaceRef records.
        """
        rows = self._client.fetchall(
            """SELECT * FROM product_snapshots
               WHERE run_id = (
                   SELECT MAX(id) FROM pipeline_runs WHERE status = 'COMPLETED'
               )"""
        )
        result: dict[str, list[MarketplaceRef]] = {}
        for row in rows:
            sku = row["sku"]
            if sku not in result:
                result[sku] = []
            result[sku].append(self._row_to_ref(row))
        return result

    def get_grouped_by_run(self, run_id: int) -> dict[str, list[MarketplaceRef]]:
        """Fetch marketplace snapshots grouped by SKU for a specific run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            Dict mapping SKU to list of MarketplaceRef records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM product_snapshots WHERE run_id = ?",
            (run_id,),
        )
        result: dict[str, list[MarketplaceRef]] = {}
        for row in rows:
            sku = row["sku"]
            if sku not in result:
                result[sku] = []
            result[sku].append(self._row_to_ref(row))
        return result

    @staticmethod
    def _row_to_ref(row: object) -> MarketplaceRef:
        """Map a database row to a MarketplaceRef model.

        Args:
            row: sqlite3.Row from a SELECT query.

        Returns:
            MarketplaceRef record.
        """
        return MarketplaceRef(
            marketplace=row["marketplace"],
            product_id=row["product_id"],
            product_url=row["product_url"],
            selling_price=row["price"],
            currency=row["currency"],
            in_stock=row["stock"] == "IN_STOCK",
        )
