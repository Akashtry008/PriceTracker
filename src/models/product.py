"""Shared domain model for discovered products across marketplaces."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


class Product(BaseModel):
    """Normalized product record returned by every discovery module.

    ``product_id`` holds marketplace-specific identifiers (ASIN on Amazon,
    FSN on Flipkart, etc.) so downstream normalization and n8n workflows
    can treat all sources uniformly.
    """

    marketplace: str = Field(..., min_length=1, description="Source marketplace name.")
    product_id: str = Field(
        ...,
        min_length=1,
        description="Marketplace-specific product identifier (e.g. ASIN).",
    )
    name: str = Field(..., min_length=1, description="Display name of the product.")
    url: str = Field(..., min_length=1, description="Canonical product page URL.")
    image_url: str | None = Field(
        default=None,
        description="Primary product image URL when available.",
    )
    discovered_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the product was discovered.",
    )

    @field_validator("marketplace", "product_id", "name", "url")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        """Strip leading and trailing whitespace from string fields."""
        return value.strip()

    @field_validator("image_url")
    @classmethod
    def normalize_image_url(cls, value: str | None) -> str | None:
        """Return None for empty image URLs."""
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def dedupe_key(self) -> tuple[str, str, str]:
        """Return a composite key used for deduplication (marketplace, id, url)."""
        return (self.marketplace.lower(), self.product_id.upper(), self.url.rstrip("/"))

    def to_export_dict(self) -> dict[str, str | None]:
        """Serialize to a flat dict suitable for CSV/JSON export."""
        return {
            "marketplace": self.marketplace,
            "product_name": self.name,
            "asin": self.product_id,
            "product_url": self.url,
            "image_url": self.image_url,
            "discovered_at": self.discovered_at.isoformat(),
        }
