"""Validates Claude JSON responses against Pydantic schemas."""

from __future__ import annotations

from loguru import logger

from src.ai.schemas import NormalizationResponse, NormalizedGroupResponse


class ResponseValidator:
    """Validates and normalizes raw Claude JSON output.

    Ensures the response conforms to expected structure. Invalid groups
    are logged and dropped rather than failing the entire batch.
    """

    @staticmethod
    def validate_normalization(raw_json: dict) -> NormalizationResponse:
        """Validate a raw JSON dict as a NormalizationResponse.

        Args:
            raw_json: Parsed JSON dict from Claude.

        Returns:
            Validated NormalizationResponse.

        Raises:
            ValueError: If the response structure is fundamentally invalid
                (missing 'products' key or empty list).
        """
        if "products" not in raw_json:
            raise ValueError(
                "Claude response missing 'products' key. "
                f"Got keys: {list(raw_json.keys())}"
            )

        raw_products = raw_json["products"]
        if not isinstance(raw_products, list) or len(raw_products) == 0:
            raise ValueError(
                "Claude response 'products' must be a non-empty list."
            )

        valid_groups: list[NormalizedGroupResponse] = []
        for idx, raw_group in enumerate(raw_products):
            try:
                group = NormalizedGroupResponse(**raw_group)
                valid_groups.append(group)
            except Exception as exc:
                logger.warning(
                    "Dropping invalid product group at index {}: {}",
                    idx,
                    exc,
                )
                continue

        if not valid_groups:
            raise ValueError(
                "All product groups in Claude response were invalid."
            )

        return NormalizationResponse(products=valid_groups)
