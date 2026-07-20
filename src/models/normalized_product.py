"""Canonical product model after cross-marketplace normalization."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class MarketplaceRef(BaseModel):
    """Reference to a specific marketplace listing for a normalized product."""

    marketplace: str = Field(..., min_length=1, description="Marketplace name.")
    product_id: str = Field(..., min_length=1, description="Marketplace-specific product ID.")
    product_url: str = Field(..., min_length=1, description="Product page URL.")
    selling_price: float | None = Field(
        default=None, ge=0, description="Current selling price."
    )
    currency: str = Field(
        default="INR", min_length=3, max_length=3, description="ISO 4217 currency code."
    )
    in_stock: bool = Field(
        default=False, description="Whether the product is currently in stock."
    )


class NormalizedProduct(BaseModel):
    """Canonical product record after LLM-driven normalization.

    Groups multiple marketplace listings into a single physical product
    with standardized attributes.
    """

    sku: str = Field(
        ...,
        min_length=1,
        description="Auto-generated canonical SKU from the product name.",
    )
    canonical_name: str = Field(
        ..., min_length=1, description="Standardized product display name."
    )
    brand: str = Field(..., min_length=1, description="Extracted brand name.")
    size: str | None = Field(
        default=None, description="Product size/volume (e.g. '100ml', '50g')."
    )
    variant: str | None = Field(
        default=None, description="Product variant (e.g. 'Fragrance Free', 'SPF 50')."
    )
    category: str | None = Field(
        default=None, description="Product category (e.g. 'Sunscreen', 'Moisturizer')."
    )
    marketplaces: list[MarketplaceRef] = Field(
        default_factory=list,
        description="All marketplace listings for this product.",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for the normalization (0.0–1.0).",
    )
    normalized_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when normalization was performed.",
    )

    def to_export_dict(self) -> dict:
        """Serialize to a flat dict suitable for CSV/JSON export."""
        marketplace_ids = [ref.product_id for ref in self.marketplaces]
        marketplace_names = [ref.marketplace for ref in self.marketplaces]
        marketplace_urls = [ref.product_url for ref in self.marketplaces]
        prices = [ref.selling_price for ref in self.marketplaces]
        in_stocks = [ref.in_stock for ref in self.marketplaces]

        return {
            "sku": self.sku,
            "canonical_name": self.canonical_name,
            "brand": self.brand,
            "size": self.size,
            "variant": self.variant,
            "category": self.category,
            "marketplaces": ", ".join(marketplace_names),
            "product_ids": ", ".join(marketplace_ids),
            "product_urls": " | ".join(marketplace_urls),
            "prices": ", ".join(str(p) if p is not None else "N/A" for p in prices),
            "in_stock": ", ".join("Yes" if s else "No" for s in in_stocks),
            "confidence": self.confidence,
            "normalized_at": self.normalized_at.isoformat(),
        }
