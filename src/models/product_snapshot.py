"""Domain model for point-in-time product price and stock snapshots."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class StockStatus(StrEnum):
    """Normalized availability states shared across marketplace scrapers."""

    IN_STOCK = "IN_STOCK"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    UNKNOWN = "UNKNOWN"


class ProductSnapshot(BaseModel):
    """Point-in-time price and stock record for a single marketplace listing.

    Unlike ``Product`` (discovery catalog), ``ProductSnapshot`` captures
    mutable commerce data at scrape time. Multiple snapshots over time form
    the historical dataset used for change detection in later phases.
    """

    marketplace: str = Field(..., min_length=1, description="Source marketplace name.")
    product_id: str = Field(
        ...,
        min_length=1,
        description="Marketplace-specific product identifier (e.g. ASIN).",
    )
    product_name: str = Field(..., min_length=1, description="Product display name.")
    product_url: str = Field(..., min_length=1, description="Canonical product page URL.")
    selling_price: float | None = Field(
        default=None,
        ge=0,
        description="Current selling price in ``currency``.",
    )
    mrp: float | None = Field(
        default=None,
        ge=0,
        description="Maximum retail price (list price) in ``currency``.",
    )
    discount_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Discount percentage when available.",
    )
    stock_status: StockStatus = Field(
        default=StockStatus.UNKNOWN,
        description="Normalized stock availability.",
    )
    currency: str = Field(
        default="INR",
        min_length=3,
        max_length=3,
        description="ISO 4217 currency code.",
    )
    scraped_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the snapshot was captured.",
    )

    @field_validator("marketplace", "product_id", "product_name", "product_url", "currency")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        """Strip leading and trailing whitespace from string fields."""
        return value.strip()

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        """Normalize currency codes to uppercase."""
        return value.strip().upper()

    @field_validator("stock_status", mode="before")
    @classmethod
    def coerce_stock_status(cls, value: StockStatus | str) -> StockStatus:
        """Accept enum values or normalized string literals."""
        if isinstance(value, StockStatus):
            return value
        normalized = str(value).strip().upper().replace(" ", "_")
        try:
            return StockStatus(normalized)
        except ValueError:
            return StockStatus.UNKNOWN

    def to_export_dict(self) -> dict[str, str | float | None]:
        """Serialize to a flat dict suitable for CSV/JSON export."""
        return {
            "marketplace": self.marketplace,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "product_url": self.product_url,
            "selling_price": self.selling_price,
            "mrp": self.mrp,
            "discount_percent": self.discount_percent,
            "stock_status": self.stock_status.value,
            "currency": self.currency,
            "scraped_at": self.scraped_at.isoformat(),
        }

    @classmethod
    def from_product_with_defaults(
        cls,
        marketplace: str,
        product_id: str,
        product_name: str,
        product_url: str,
        *,
        currency: str = "INR",
    ) -> ProductSnapshot:
        """Create a placeholder snapshot when scraping fails for a product.

        Args:
            marketplace: Marketplace name from the discovery catalog.
            product_id: Marketplace product identifier.
            product_name: Product display name.
            product_url: Product page URL.
            currency: ISO currency code. Defaults to INR.

        Returns:
            A snapshot with ``None`` price fields and ``UNKNOWN`` stock status.
        """
        return cls(
            marketplace=marketplace,
            product_id=product_id,
            product_name=product_name,
            product_url=product_url,
            selling_price=None,
            mrp=None,
            discount_percent=None,
            stock_status=StockStatus.UNKNOWN,
            currency=currency,
        )
