"""Unit tests for AI request/response schemas."""

from __future__ import annotations

import pytest

from src.ai.schemas import (
    ClaudeRequest,
    NormalizationResponse,
    NormalizedGroupResponse,
    SnapshotForLLM,
)


# ---------------------------------------------------------------------------
# SnapshotForLLM
# ---------------------------------------------------------------------------


class TestSnapshotForLLM:
    """Tests for the SnapshotForLLM schema."""

    def test_minimal_fields(self) -> None:
        snap = SnapshotForLLM(
            marketplace="Amazon",
            product_id="B001",
            product_name="Sunscreen 100ml",
            product_url="https://amazon.in/dp/B001",
            stock_status="IN_STOCK",
        )
        assert snap.selling_price is None
        assert snap.currency == "INR"

    def test_all_fields(self) -> None:
        snap = SnapshotForLLM(
            marketplace="Flipkart",
            product_id="FSN001",
            product_name="Moisturizer 50g",
            product_url="https://flipkart.com/p/FSN001",
            selling_price=499.0,
            mrp=699.0,
            discount_percent=28.6,
            stock_status="IN_STOCK",
            currency="INR",
        )
        assert snap.selling_price == 499.0
        assert snap.mrp == 699.0


# ---------------------------------------------------------------------------
# NormalizedGroupResponse
# ---------------------------------------------------------------------------


class TestNormalizedGroupResponse:
    """Tests for the NormalizedGroupResponse schema."""

    def test_valid_group(self) -> None:
        group = NormalizedGroupResponse(
            canonical_name="Dermatouch Sunscreen SPF 50",
            brand="Dermatouch",
            size="100ml",
            variant="SPF 50",
            category="Sunscreen",
            confidence=0.9,
            product_ids=["B001", "FSN001"],
        )
        assert group.confidence == 0.9
        assert len(group.product_ids) == 2

    def test_defaults(self) -> None:
        group = NormalizedGroupResponse(
            canonical_name="Test Product",
            brand="TestBrand",
        )
        assert group.size is None
        assert group.confidence == 1.0
        assert group.product_ids == []

    def test_empty_canonical_name_rejected(self) -> None:
        with pytest.raises(Exception):
            NormalizedGroupResponse(
                canonical_name="",
                brand="Brand",
            )


# ---------------------------------------------------------------------------
# NormalizationResponse
# ---------------------------------------------------------------------------


class TestNormalizationResponse:
    """Tests for the NormalizationResponse schema."""

    def test_empty_products(self) -> None:
        resp = NormalizationResponse(products=[])
        assert len(resp.products) == 0

    def test_multiple_products(self) -> None:
        groups = [
            NormalizedGroupResponse(
                canonical_name=f"Product {i}",
                brand="Brand",
                product_ids=[f"ID{i}"],
            )
            for i in range(3)
        ]
        resp = NormalizationResponse(products=groups)
        assert len(resp.products) == 3


# ---------------------------------------------------------------------------
# ClaudeRequest.to_text()
# ---------------------------------------------------------------------------


class TestClaudeRequestToText:
    """Tests for ClaudeRequest.to_text() formatting."""

    def test_single_snapshot(self) -> None:
        snap = SnapshotForLLM(
            marketplace="Amazon",
            product_id="B001",
            product_name="Sunscreen SPF 50 100ml",
            product_url="https://amazon.in/dp/B001",
            selling_price=549.0,
            mrp=799.0,
            discount_percent=31.3,
            stock_status="IN_STOCK",
            currency="INR",
        )
        req = ClaudeRequest(snapshots=[snap], brand="Dermatouch")
        text = req.to_text()
        assert "Amazon" in text
        assert "B001" in text
        assert "549.0 INR" in text
        assert "[1]" in text

    def test_multiple_snapshots(self) -> None:
        snaps = [
            SnapshotForLLM(
                marketplace="Amazon",
                product_id="B001",
                product_name="Product A",
                product_url="https://amazon.in/dp/B001",
                stock_status="IN_STOCK",
            ),
            SnapshotForLLM(
                marketplace="Flipkart",
                product_id="FSN001",
                product_name="Product A",
                product_url="https://flipkart.com/p/FSN001",
                selling_price=399.0,
                stock_status="IN_STOCK",
            ),
        ]
        req = ClaudeRequest(snapshots=snaps, brand="Dermatouch")
        text = req.to_text()
        assert "[1]" in text
        assert "[2]" in text
        assert "N/A" in text

    def test_none_prices(self) -> None:
        snap = SnapshotForLLM(
            marketplace="Amazon",
            product_id="B001",
            product_name="Product",
            product_url="https://amazon.in/dp/B001",
            stock_status="OUT_OF_STOCK",
        )
        req = ClaudeRequest(snapshots=[snap], brand="Brand")
        text = req.to_text()
        assert "Price: N/A" in text
        assert "MRP: N/A" in text
