"""Reusable comparison pipeline — the core of Phase 5.

Loads previous run, persists current run, compares, generates events,
and stores them. Callable from CLI, n8n, and tests.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.models.change_event import ChangeEvent
from src.models.normalized_product import NormalizedProduct
from src.models.pipeline_run import PipelineRun
from src.services.baseline_manager import BaselineManager
from src.services.change_detector import ChangeDetector, ChangeDetectorConfig
from src.services.comparison_engine import ComparisonEngine
from src.services.change_event_exporter import ChangeEventExporter
from src.storage.migrations import run_migrations
from src.storage.repositories.change_event_repository import ChangeEventRepository
from src.storage.repositories.normalized_product_repository import (
    NormalizedProductRepository,
)
from src.storage.repositories.pipeline_run_repository import PipelineRunRepository
from src.storage.repositories.snapshot_repository import SnapshotRepository
from src.storage.sqlite_client import SQLiteClient


class ComparisonPipeline:
    """End-to-end comparison pipeline.

    Orchestrates the full flow:
    1. Initialize DB + migrations
    2. Create pipeline run record
    3. Persist normalized products + snapshots
    4. Check if baseline (first run)
    5. Load previous run products
    6. Compare current vs previous
    7. Generate change events
    8. Store events
    9. Export CSV/JSON
    10. Return events

    Args:
        db_path: Path to the SQLite database file.
        config: Optional change detector configuration.
    """

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        config: ChangeDetectorConfig | None = None,
    ) -> None:
        self._db_path = db_path
        self._config = config

    def run(
        self,
        normalized_products: list[NormalizedProduct],
        csv_path: Path | None = None,
        json_path: Path | None = None,
    ) -> list[ChangeEvent]:
        """Execute the full comparison pipeline.

        Args:
            normalized_products: Current run's normalized products.
            csv_path: Optional CSV output path for change events.
            json_path: Optional JSON output path for change events.

        Returns:
            List of generated ChangeEvent records.
        """
        with SQLiteClient(self._db_path) as client:
            run_migrations(client)

            run_repo = PipelineRunRepository(client)
            norm_repo = NormalizedProductRepository(client)
            snap_repo = SnapshotRepository(client)
            event_repo = ChangeEventRepository(client)
            baseline_mgr = BaselineManager(run_repo)

            run = PipelineRun()
            run_id = run_repo.create(run)
            run.id = run_id

            logger.info("Opened SQLite...")

            logger.info("Current products: {}", len(normalized_products))

            norm_repo.insert_batch(run_id, normalized_products)
            snap_repo.upsert_from_products(run_id, normalized_products)
            run.normalized_products = len(normalized_products)

            if not baseline_mgr.should_generate_events():
                run.products_discovered = len(normalized_products)
                run.mark_completed()
                run_repo.update(run)
                logger.info("Baseline run persisted — no events generated.")
                return []

            prev_run_id = baseline_mgr.get_previous_run_id()
            if prev_run_id is None:
                run.mark_completed()
                run_repo.update(run)
                logger.warning(
                    "No previous completed run found — skipping comparison."
                )
                return []

            logger.info("Loaded previous run.")

            prev_products = norm_repo.get_by_run(prev_run_id)
            prev_refs_by_sku = snap_repo.get_grouped_by_run(prev_run_id)

            for p in prev_products:
                p.marketplaces = prev_refs_by_sku.get(p.sku, [])

            prev_dict = {p.sku: p for p in prev_products}
            curr_dict = {p.sku: p for p in normalized_products}

            logger.info("Previous products: {}", len(prev_products))

            engine = ComparisonEngine()
            comparison = engine.compare(curr_dict, prev_dict)

            detector = ChangeDetector(self._config)
            events = detector.detect(comparison, run_id)

            event_repo.insert_batch(run_id, events)
            run.change_events_generated = len(events)

            logger.info(
                "Detected {} events.", len(events)
            )

            if csv_path and json_path:
                ChangeEventExporter.save_events(events, csv_path, json_path)

            run.mark_completed()
            run_repo.update(run)

            logger.info("Saved {} events", len(events))
            logger.info("Pipeline complete.")

            return events
