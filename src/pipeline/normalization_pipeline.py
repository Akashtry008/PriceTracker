"""Reusable normalization pipeline callable from CLI, n8n, and tests."""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.ai.claude_client import ClaudeClient
from src.ai.normalizer import ProductNormalizer
from src.ai.rule_based_normalizer import RuleBasedNormalizer
from src.models.normalized_product import NormalizedProduct
from src.models.product_snapshot import ProductSnapshot
from src.services.normalized_exporter import NormalizedExporter


class NormalizationPipeline:
    """End-to-end normalization pipeline.

    Supports two modes:
    - **Claude** (``claude_client`` provided): LLM-driven grouping.
      Higher accuracy, requires API credits.
    - **Rule-based** (``claude_client=None``): keyword extraction and
      heuristic grouping. Free, fast, deterministic.

    Args:
        claude_client: Configured ClaudeClient instance, or ``None``
            to use rule-based normalization.
        batch_size: Number of snapshots per Claude request (ignored
            in rule-based mode).
    """

    def __init__(
        self,
        claude_client: ClaudeClient | None = None,
        batch_size: int = 20,
    ) -> None:
        self._claude_client = claude_client
        self._batch_size = batch_size

    def run(
        self,
        snapshots: list[ProductSnapshot],
        brand: str,
        csv_path: Path | None = None,
        json_path: Path | None = None,
    ) -> list[NormalizedProduct]:
        """Execute the full normalization pipeline.

        Args:
            snapshots: ProductSnapshot records from marketplace scrapers.
            brand: Brand name for normalization context.
            csv_path: Optional CSV output path.
            json_path: Optional JSON output path.

        Returns:
            List of NormalizedProduct records.
        """
        if not snapshots:
            logger.warning("No snapshots provided — pipeline finished early.")
            return []

        logger.info(
            "Starting normalization pipeline with {} snapshots.", len(snapshots)
        )

        if self._claude_client is not None:
            normalizer = ProductNormalizer(self._claude_client, self._batch_size)
            normalized = normalizer.normalize(snapshots, brand)
        else:
            logger.info("No Claude API key — using rule-based normalization.")
            normalizer = RuleBasedNormalizer(brand)
            normalized = normalizer.normalize(snapshots)

        if csv_path and json_path:
            NormalizedExporter.save_normalized(
                normalized, csv_path, json_path
            )

        logger.info(
            "Normalization pipeline complete: {} products.", len(normalized)
        )
        return normalized
