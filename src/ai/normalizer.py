"""Core product normalization logic.

Accepts a list of ProductSnapshot records, batches them, calls Claude
for grouping, and returns a list of NormalizedProduct records.
"""

from __future__ import annotations

import hashlib
import re
import uuid

from loguru import logger

from src.ai.claude_client import ClaudeClient
from src.ai.prompt_builder import PromptBuilder
from src.ai.schemas import (
    ClaudeRequest,
    NormalizationResponse,
    SnapshotForLLM,
)
from src.ai.response_validator import ResponseValidator
from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.product_snapshot import ProductSnapshot


class ProductNormalizer:
    """Orchestrates Claude-driven product normalization.

    Batches snapshots, sends to Claude, validates responses, and
    maps results to NormalizedProduct domain models.

    Args:
        claude_client: Configured ClaudeClient instance.
        batch_size: Maximum snapshots per Claude request.
    """

    def __init__(
        self,
        claude_client: ClaudeClient,
        batch_size: int = 20,
    ) -> None:
        self._client = claude_client
        self._batch_size = batch_size
        self._validator = ResponseValidator()

    @staticmethod
    def _generate_sku(name: str, brand: str) -> str:
        """Generate a deterministic, human-readable SKU from product attributes.

        Format: ``BRAND-CATEGORY-VARIANT-SIZE`` (e.g. ``DT-SUNSCREEN-SPF50-100ML``).
        Falls back to ``BRAND-HASH`` for products without size/variant/category.
        Appends a short hash suffix on collision risk.

        Args:
            name: Canonical product name.
            brand: Brand name.

        Returns:
            Semantic SKU string (uppercase, hyphen-separated).
        """
        words = re.findall(r"[a-zA-Z0-9]+", name.lower())
        brand_code = re.sub(r"[^a-zA-Z0-9]", "", brand.upper())[:2]

        size_tokens = {"ml", "g", "kg", "l", "ltr", "litre", "liter", "oz", "gm", "kg"}
        variant_tokens = {
            "spf", "uv", "pa", "niacinamide", "retinol", "vitamin",
            "hyaluronic", "salicylic", "glycolic", "azelaic", "cica",
        }

        size_parts: list[str] = []
        variant_parts: list[str] = []
        category_parts: list[str] = []

        for word in words:
            if word in size_tokens or any(word.endswith(t) for t in size_tokens):
                size_parts.append(word.upper())
            elif word in variant_tokens:
                variant_parts.append(word.upper())
            else:
                category_parts.append(word.upper())

        category_str = "-".join(category_parts[:3]) if category_parts else None
        variant_str = "-".join(variant_parts[:2]) if variant_parts else None
        size_str = "-".join(size_parts[:1]) if size_parts else None

        parts = [p for p in [brand_code, category_str, variant_str, size_str] if p]

        if len(parts) < 2:
            name_hash = hashlib.sha256(
                f"{brand.lower()}_{name.lower()}".encode()
            ).hexdigest()[:8]
            parts.append(name_hash.upper())

        return "-".join(parts)

    @staticmethod
    def _snapshots_to_llm(snapshots: list[ProductSnapshot]) -> list[SnapshotForLLM]:
        """Convert ProductSnapshot models to SnapshotForLLM for the API.

        Args:
            snapshots: List of ProductSnapshot domain models.

        Returns:
            List of SnapshotForLLM schemas.
        """
        return [
            SnapshotForLLM(
                marketplace=s.marketplace,
                product_id=s.product_id,
                product_name=s.product_name,
                product_url=s.product_url,
                selling_price=s.selling_price,
                mrp=s.mrp,
                discount_percent=s.discount_percent,
                stock_status=s.stock_status.value,
                currency=s.currency,
            )
            for s in snapshots
        ]

    def _call_claude(
        self, snapshots: list[ProductSnapshot], brand: str
    ) -> NormalizationResponse:
        """Send one batch to Claude and validate the response.

        Args:
            snapshots: ProductSnapshot records for this batch.
            brand: Brand name for context.

        Returns:
            Validated NormalizationResponse.

        Raises:
            ValueError: If Claude returns invalid data after retry.
        """
        llm_snapshots = self._snapshots_to_llm(snapshots)
        request = ClaudeRequest(snapshots=llm_snapshots, brand=brand)

        system_prompt = PromptBuilder.normalization_system(brand)
        user_message = PromptBuilder.normalization_user(
            request.to_text(), brand
        )

        raw_json = self._client.chat_json(system_prompt, user_message)
        return self._validator.validate_normalization(raw_json)

    def _build_lookup(
        self, snapshots: list[ProductSnapshot]
    ) -> dict[str, ProductSnapshot]:
        """Build a product_id → snapshot lookup map.

        Args:
            snapshots: All snapshots in the current batch.

        Returns:
            Dict mapping product_id to its ProductSnapshot.
        """
        return {s.product_id: s for s in snapshots}

    def _map_to_domain(
        self,
        response: NormalizationResponse,
        snapshot_lookup: dict[str, ProductSnapshot],
        brand: str,
    ) -> list[NormalizedProduct]:
        """Map validated Claude response to NormalizedProduct domain models.

        Args:
            response: Validated NormalizationResponse.
            snapshot_lookup: product_id → ProductSnapshot mapping.
            brand: Brand name.

        Returns:
            List of NormalizedProduct domain models.
        """
        results: list[NormalizedProduct] = []

        for group in response.products:
            marketplace_refs: list[MarketplaceRef] = []
            for pid in group.product_ids:
                snap = snapshot_lookup.get(pid)
                if snap is None:
                    logger.warning(
                        "Product ID '{}' not found in batch — skipping.", pid
                    )
                    continue
                marketplace_refs.append(
                    MarketplaceRef(
                        marketplace=snap.marketplace,
                        product_id=snap.product_id,
                        product_url=snap.product_url,
                        selling_price=snap.selling_price,
                        currency=snap.currency,
                        in_stock=snap.stock_status.value == "IN_STOCK",
                    )
                )

            if not marketplace_refs:
                logger.warning(
                    "No valid marketplace refs for group '{}' — skipping.",
                    group.canonical_name,
                )
                continue

            sku = self._generate_sku(group.canonical_name, brand)

            results.append(
                NormalizedProduct(
                    sku=sku,
                    canonical_name=group.canonical_name,
                    brand=brand,
                    size=group.size,
                    variant=group.variant,
                    category=group.category,
                    marketplaces=marketplace_refs,
                    confidence=group.confidence,
                )
            )

        return results

    def normalize(
        self,
        snapshots: list[ProductSnapshot],
        brand: str,
    ) -> list[NormalizedProduct]:
        """Normalize a list of ProductSnapshots via Claude in batches.

        Args:
            snapshots: All scraped product snapshots.
            brand: Brand name for context.

        Returns:
            Deduplicated list of NormalizedProduct records.

        Raises:
            ValueError: If snapshots list is empty.
        """
        if not snapshots:
            raise ValueError("Cannot normalize an empty snapshot list.")

        all_results: list[NormalizedProduct] = []
        total_batches = (
            len(snapshots) + self._batch_size - 1
        ) // self._batch_size

        for batch_idx in range(total_batches):
            start = batch_idx * self._batch_size
            end = min(start + self._batch_size, len(snapshots))
            batch = snapshots[start:end]

            logger.info(
                "Normalizing batch {}/{} ({} products)",
                batch_idx + 1,
                total_batches,
                len(batch),
            )

            try:
                response = self._call_claude(batch, brand)
                lookup = self._build_lookup(batch)
                batch_results = self._map_to_domain(response, lookup, brand)
                all_results.extend(batch_results)

                logger.info(
                    "Batch {}/{} produced {} normalized products.",
                    batch_idx + 1,
                    total_batches,
                    len(batch_results),
                )
            except ValueError as exc:
                logger.error(
                    "Batch {}/{} failed: {} — skipping.",
                    batch_idx + 1,
                    total_batches,
                    exc,
                )
                continue

        deduped = self._deduplicate(all_results)
        logger.info(
            "Normalization complete: {} products from {} snapshots "
            "(deduped {} duplicates).",
            len(deduped),
            len(snapshots),
            len(all_results) - len(deduped),
        )
        return deduped

    @staticmethod
    def _deduplicate(products: list[NormalizedProduct]) -> list[NormalizedProduct]:
        """Remove duplicate NormalizedProduct records by SKU.

        Args:
            products: Potentially duplicate product list.

        Returns:
            Deduplicated list (keeps first occurrence).
        """
        seen_skus: set[str] = set()
        deduped: list[NormalizedProduct] = []
        for product in products:
            if product.sku not in seen_skus:
                seen_skus.add(product.sku)
                deduped.append(product)
        return deduped
