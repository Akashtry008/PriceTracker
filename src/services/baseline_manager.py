"""Baseline management for the first pipeline run."""

from __future__ import annotations

from loguru import logger

from src.models.normalized_product import NormalizedProduct
from src.storage.repositories.pipeline_run_repository import PipelineRunRepository


class BaselineManager:
    """Determines whether the current run should be treated as a baseline.

    The first successful pipeline run becomes the baseline — no change
    events are generated. Every subsequent run compares against it.

    Args:
        run_repository: PipelineRunRepository for run lookups.
    """

    def __init__(self, run_repository: PipelineRunRepository) -> None:
        self._run_repo = run_repository

    def is_baseline(self) -> bool:
        """Check whether no completed runs exist yet.

        Returns:
            True if this is the first run (baseline).
        """
        count = self._run_repo.count_completed()
        return count == 0

    def get_previous_run_id(self) -> int | None:
        """Return the ID of the most recent completed run.

        Returns:
            Run ID or None if no completed runs exist.
        """
        run = self._run_repo.get_latest_completed()
        return run.id if run is not None else None

    def should_generate_events(self) -> bool:
        """Determine if change events should be generated.

        Returns False on the baseline run, True otherwise.

        Returns:
            True if events should be generated.
        """
        if self.is_baseline():
            logger.info("Baseline run — no change events will be generated.")
            return False
        return True
