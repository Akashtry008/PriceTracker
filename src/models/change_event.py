"""Domain model for business change events detected between pipeline runs."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, Field


class EventType(StrEnum):
    """Types of business events detected by the comparison engine."""

    PRICE_DROP = "PRICE_DROP"
    PRICE_INCREASE = "PRICE_INCREASE"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    BACK_IN_STOCK = "BACK_IN_STOCK"
    NEW_PRODUCT = "NEW_PRODUCT"
    REMOVED_PRODUCT = "REMOVED_PRODUCT"
    BEST_PRICE_CHANGED = "BEST_PRICE_CHANGED"
    MARKETPLACE_PRICE_GAP = "MARKETPLACE_PRICE_GAP"


class Severity(StrEnum):
    """Event severity levels for alerting prioritization."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ChangeEvent(BaseModel):
    """A structured business event detected between two pipeline runs.

    Each event captures a meaningful change in product state — price
    movement, stock transitions, new or removed listings, or
    cross-marketplace price gaps.
    """

    event_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex[:16],
        description="Unique event identifier.",
    )
    run_id: int = Field(..., description="Pipeline run ID that detected this event.")
    sku: str = Field(..., min_length=1, description="Product SKU.")
    event_type: EventType = Field(..., description="Type of change detected.")
    old_value: str | None = Field(
        default=None, description="Previous value (string representation)."
    )
    new_value: str | None = Field(
        default=None, description="Current value (string representation)."
    )
    marketplace: str | None = Field(
        default=None,
        description="Marketplace where the change occurred (None for product-level events).",
    )
    severity: Severity = Field(
        default=Severity.LOW, description="Event severity for alerting."
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the event was created.",
    )

    def to_export_dict(self) -> dict[str, str | int | None]:
        """Serialize to a flat dict suitable for CSV/JSON export."""
        return {
            "event_id": self.event_id,
            "run_id": self.run_id,
            "sku": self.sku,
            "event_type": self.event_type.value,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "marketplace": self.marketplace,
            "severity": self.severity.value,
            "created_at": self.created_at.isoformat(),
        }
