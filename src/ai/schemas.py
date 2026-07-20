"""Pydantic schemas for Claude API request/response validation."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SnapshotForLLM(BaseModel):
    """Flat representation of a ProductSnapshot sent to Claude."""

    marketplace: str
    product_id: str
    product_name: str
    product_url: str
    selling_price: float | None = None
    mrp: float | None = None
    discount_percent: float | None = None
    stock_status: str
    currency: str = "INR"


class NormalizedGroupResponse(BaseModel):
    """One normalized product group returned by Claude."""

    canonical_name: str = Field(..., min_length=1)
    brand: str = Field(..., min_length=1)
    size: str | None = None
    variant: str | None = None
    category: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    product_ids: list[str] = Field(default_factory=list)


class NormalizationResponse(BaseModel):
    """Top-level Claude response schema for normalization."""

    products: list[NormalizedGroupResponse] = Field(default_factory=list)


class ClaudeRequest(BaseModel):
    """Structured request payload sent to Claude."""

    snapshots: list[SnapshotForLLM]
    brand: str

    def to_text(self) -> str:
        """Serialize snapshots to a human-readable text block for the prompt."""
        lines: list[str] = []
        for idx, snap in enumerate(self.snapshots, start=1):
            price_str = f"{snap.selling_price} {snap.currency}" if snap.selling_price else "N/A"
            mrp_str = f"{snap.mrp} {snap.currency}" if snap.mrp else "N/A"
            lines.append(
                f"[{idx}] Marketplace: {snap.marketplace}\n"
                f"    Product ID: {snap.product_id}\n"
                f"    Name: {snap.product_name}\n"
                f"    URL: {snap.product_url}\n"
                f"    Price: {price_str}\n"
                f"    MRP: {mrp_str}\n"
                f"    Discount: {snap.discount_percent or 'N/A'}%\n"
                f"    Stock: {snap.stock_status}"
            )
        return "\n".join(lines)
