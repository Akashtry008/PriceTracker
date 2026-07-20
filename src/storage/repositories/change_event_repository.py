"""Repository for change_events table."""

from __future__ import annotations

from src.models.change_event import ChangeEvent, EventType, Severity
from src.storage.sqlite_client import SQLiteClient


class ChangeEventRepository:
    """SQL-only repository for change_events CRUD operations.

    Args:
        client: Active SQLiteClient connection.
    """

    def __init__(self, client: SQLiteClient) -> None:
        self._client = client

    def insert_batch(
        self, run_id: int, events: list[ChangeEvent]
    ) -> None:
        """Bulk-insert change events for a given run.

        Args:
            run_id: Pipeline run ID.
            events: List of ChangeEvent records.
        """
        if not events:
            return

        self._client.executemany(
            """INSERT INTO change_events
               (event_id, run_id, sku, event_type, old_value, new_value,
                marketplace, severity, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    e.event_id,
                    run_id,
                    e.sku,
                    e.event_type.value,
                    e.old_value,
                    e.new_value,
                    e.marketplace,
                    e.severity.value,
                    e.created_at.isoformat(),
                )
                for e in events
            ],
        )
        self._client.commit()

    def get_by_run(self, run_id: int) -> list[ChangeEvent]:
        """Fetch all change events for a specific run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            List of ChangeEvent records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM change_events WHERE run_id = ?",
            (run_id,),
        )
        return [self._row_to_model(row) for row in rows]

    def get_by_run_and_type(
        self, run_id: int, event_type: EventType
    ) -> list[ChangeEvent]:
        """Fetch change events filtered by run and event type.

        Args:
            run_id: Pipeline run ID.
            event_type: EventType to filter by.

        Returns:
            List of matching ChangeEvent records.
        """
        rows = self._client.fetchall(
            "SELECT * FROM change_events WHERE run_id = ? AND event_type = ?",
            (run_id, event_type.value),
        )
        return [self._row_to_model(row) for row in rows]

    def get_by_severity(
        self, run_id: int, min_severity: Severity
    ) -> list[ChangeEvent]:
        """Fetch change events at or above a severity threshold.

        Args:
            run_id: Pipeline run ID.
            min_severity: Minimum severity level.

        Returns:
            List of ChangeEvent records meeting the threshold.
        """
        severity_order = [
            Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL
        ]
        min_idx = severity_order.index(min_severity)
        threshold_values = [s.value for s in severity_order[min_idx:]]

        placeholders = ", ".join("?" * len(threshold_values))
        rows = self._client.fetchall(
            f"SELECT * FROM change_events WHERE run_id = ? "
            f"AND severity IN ({placeholders})",
            (run_id, *threshold_values),
        )
        return [self._row_to_model(row) for row in rows]

    def count_by_run(self, run_id: int) -> int:
        """Return the count of change events for a run.

        Args:
            run_id: Pipeline run ID.

        Returns:
            Number of change events.
        """
        row = self._client.fetchone(
            "SELECT COUNT(*) as c FROM change_events WHERE run_id = ?",
            (run_id,),
        )
        return int(row["c"]) if row else 0

    @staticmethod
    def _row_to_model(row: object) -> ChangeEvent:
        """Map a database row to a ChangeEvent model.

        Args:
            row: sqlite3.Row from a SELECT query.

        Returns:
            ChangeEvent record.
        """
        return ChangeEvent(
            event_id=row["event_id"],
            run_id=row["run_id"],
            sku=row["sku"],
            event_type=EventType(row["event_type"]),
            old_value=row["old_value"],
            new_value=row["new_value"],
            marketplace=row["marketplace"],
            severity=Severity(row["severity"]),
            created_at=row["created_at"],
        )
