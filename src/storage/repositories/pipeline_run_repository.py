"""Repository for pipeline_runs table."""

from __future__ import annotations

import json

from src.models.pipeline_run import PipelineRun, RunStatus
from src.storage.sqlite_client import SQLiteClient


class PipelineRunRepository:
    """SQL-only repository for pipeline_runs CRUD operations.

    Args:
        client: Active SQLiteClient connection.
    """

    def __init__(self, client: SQLiteClient) -> None:
        self._client = client

    def create(self, run: PipelineRun) -> int:
        """Insert a new pipeline run and return its ID.

        Args:
            run: PipelineRun model (typically with status=RUNNING).

        Returns:
            Auto-generated run ID.
        """
        cursor = self._client.execute(
            """INSERT INTO pipeline_runs
               (started_at, status, marketplaces_processed, products_discovered,
                snapshots_scraped, normalized_products, change_events_generated,
                discovery_errors, scraping_errors, normalization_errors,
                comparison_errors, duration_ms, git_commit, app_version,
                claude_model, metadata_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run.started_at.isoformat(),
                run.status.value,
                run.marketplaces_processed,
                run.products_discovered,
                run.snapshots_scraped,
                run.normalized_products,
                run.change_events_generated,
                run.discovery_errors,
                run.scraping_errors,
                run.normalization_errors,
                run.comparison_errors,
                run.duration_ms,
                run.git_commit,
                run.app_version,
                run.claude_model,
                json.dumps(run.metadata),
            ),
        )
        self._client.commit()
        return cursor.lastrowid  # type: ignore[return-value]

    def update(self, run: PipelineRun) -> None:
        """Update an existing pipeline run in place.

        Args:
            run: PipelineRun with ``id`` set to the target row.
        """
        if run.id is None:
            raise ValueError("Cannot update a run without an ID.")

        self._client.execute(
            """UPDATE pipeline_runs SET
               completed_at = ?, status = ?,
               marketplaces_processed = ?, products_discovered = ?,
               snapshots_scraped = ?, normalized_products = ?,
               change_events_generated = ?,
               discovery_errors = ?, scraping_errors = ?,
               normalization_errors = ?, comparison_errors = ?,
               duration_ms = ?, git_commit = ?, app_version = ?,
               claude_model = ?, metadata_json = ?
               WHERE id = ?""",
            (
                run.completed_at.isoformat() if run.completed_at else None,
                run.status.value,
                run.marketplaces_processed,
                run.products_discovered,
                run.snapshots_scraped,
                run.normalized_products,
                run.change_events_generated,
                run.discovery_errors,
                run.scraping_errors,
                run.normalization_errors,
                run.comparison_errors,
                run.duration_ms,
                run.git_commit,
                run.app_version,
                run.claude_model,
                json.dumps(run.metadata),
                run.id,
            ),
        )
        self._client.commit()

    def get_by_id(self, run_id: int) -> PipelineRun | None:
        """Fetch a single pipeline run by ID.

        Args:
            run_id: The run ID to look up.

        Returns:
            PipelineRun or None if not found.
        """
        row = self._client.fetchone(
            "SELECT * FROM pipeline_runs WHERE id = ?", (run_id,)
        )
        if row is None:
            return None
        return self._row_to_model(row)

    def get_latest_completed(self) -> PipelineRun | None:
        """Fetch the most recent COMPLETED pipeline run.

        Returns:
            PipelineRun or None if no completed runs exist.
        """
        row = self._client.fetchone(
            "SELECT * FROM pipeline_runs WHERE status = ? "
            "ORDER BY completed_at DESC LIMIT 1",
            (RunStatus.COMPLETED.value,),
        )
        if row is None:
            return None
        return self._row_to_model(row)

    def get_latest(self) -> PipelineRun | None:
        """Fetch the most recent pipeline run (any status).

        Returns:
            PipelineRun or None if no runs exist.
        """
        row = self._client.fetchone(
            "SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1"
        )
        if row is None:
            return None
        return self._row_to_model(row)

    def count_completed(self) -> int:
        """Return the count of completed pipeline runs.

        Returns:
            Number of completed runs.
        """
        row = self._client.fetchone(
            "SELECT COUNT(*) as c FROM pipeline_runs WHERE status = ?",
            (RunStatus.COMPLETED.value,),
        )
        return int(row["c"]) if row else 0

    @staticmethod
    def _row_to_model(row: object) -> PipelineRun:
        """Map a database row to a PipelineRun model.

        Args:
            row: sqlite3.Row from a SELECT query.

        Returns:
            Fully hydrated PipelineRun.
        """
        return PipelineRun(
            id=row["id"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            status=RunStatus(row["status"]),
            marketplaces_processed=row["marketplaces_processed"],
            products_discovered=row["products_discovered"],
            snapshots_scraped=row["snapshots_scraped"],
            normalized_products=row["normalized_products"],
            change_events_generated=row["change_events_generated"],
            discovery_errors=row["discovery_errors"],
            scraping_errors=row["scraping_errors"],
            normalization_errors=row["normalization_errors"],
            comparison_errors=row["comparison_errors"],
            duration_ms=row["duration_ms"],
            git_commit=row["git_commit"],
            app_version=row["app_version"],
            claude_model=row["claude_model"],
            metadata=json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        )
