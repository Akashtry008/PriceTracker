"""Tests for RuleBasedNormalizer."""

from __future__ import annotations

import pytest

from src.ai.rule_based_normalizer import RuleBasedNormalizer
from src.models.product_snapshot import ProductSnapshot, StockStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _snap(
    name: str,
    marketplace: str = "Amazon",
    pid: str | None = None,
    price: float = 100.0,
) -> ProductSnapshot:
    """Create a minimal ProductSnapshot for testing."""
    return ProductSnapshot(
        marketplace=marketplace,
        product_id=pid or f"PID-{abs(hash(name)) % 10000:04d}",
        product_name=name,
        product_url=f"https://example.com/{abs(hash(name)) % 10000:04d}",
        selling_price=price,
        mrp=price,
        stock_status=StockStatus.IN_STOCK,
    )


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------


class TestExtractFeatures:
    def test_extracts_size_ml(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Sunscreen SPF50 100ml")
        assert feats["size"] is not None
        assert feats["size"].lower() == "100ml"

    def test_extracts_size_g(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Face Cream 50g")
        assert feats["size"] is not None
        assert feats["size"].lower() == "50g"

    def test_extracts_size_with_space(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Sunscreen 100 ml")
        assert feats["size"] is not None
        assert feats["size"].lower() == "100ml"

    def test_extracts_spf(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Sunscreen SPF 50+")
        assert feats["spf"] is not None
        assert feats["spf"] == "SPF50"

    def test_extracts_spf_no_space(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Sunscreen SPF50")
        assert feats["spf"] is not None
        assert feats["spf"] == "SPF50"

    def test_extracts_category_face_wash(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Salicylic Acid Face Wash 150ml")
        assert feats["category"] == "FaceWash"

    def test_extracts_category_sunscreen(self) -> None:
        feats = RuleBasedNormalizer._extract_features("SPF 50 Sunscreen Gel 100ml")
        assert feats["category"] == "Sunscreen"

    def test_extracts_category_serum(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Vitamin C Serum 30ml")
        assert feats["category"] == "Serum"

    def test_extracts_variant_niacinamide(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Niacinamide Face Wash 150ml")
        assert "niacinamide" in feats["variants"]

    def test_no_size_returns_none(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Face Wash")
        assert feats["size"] is None

    def test_no_spf_returns_none(self) -> None:
        feats = RuleBasedNormalizer._extract_features("Face Cream 50g")
        assert feats["spf"] is None


# ---------------------------------------------------------------------------
# Grouping key
# ---------------------------------------------------------------------------


class TestGroupingKey:
    def test_same_product_same_key(self) -> None:
        key1 = RuleBasedNormalizer._grouping_key(
            "DERMATOUCH Sunscreen SPF 50 100ml"
        )
        key2 = RuleBasedNormalizer._grouping_key(
            "Dermatouch SPF 50 Sunscreen Gel 100 ml"
        )
        assert key1 == key2

    def test_different_size_different_key(self) -> None:
        key1 = RuleBasedNormalizer._grouping_key("Sunscreen 100ml")
        key2 = RuleBasedNormalizer._grouping_key("Sunscreen 200ml")
        assert key1 != key2

    def test_different_category_different_key(self) -> None:
        key1 = RuleBasedNormalizer._grouping_key("Face Wash 150ml")
        key2 = RuleBasedNormalizer._grouping_key("Face Cream 50g")
        assert key1 != key2


# ---------------------------------------------------------------------------
# Normalize
# ---------------------------------------------------------------------------


class TestNormalize:
    def test_empty_input(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        assert normalizer.normalize([]) == []

    def test_single_product(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen SPF 50 100ml")]
        result = normalizer.normalize(snaps)
        assert len(result) == 1
        assert result[0].brand == "Dermatouch"
        assert result[0].canonical_name == "DERMATOUCH Sunscreen SPF 50 100ml"
        assert len(result[0].marketplaces) == 1
        assert result[0].marketplaces[0].marketplace == "Amazon"

    def test_deduplicates_same_product(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [
            _snap("DERMATOUCH Sunscreen SPF 50 100ml", marketplace="Amazon"),
            _snap("Dermatouch SPF 50 Sunscreen 100ml", marketplace="Flipkart"),
        ]
        result = normalizer.normalize(snaps)
        assert len(result) == 1
        assert len(result[0].marketplaces) == 2
        marketplaces = {ref.marketplace for ref in result[0].marketplaces}
        assert marketplaces == {"Amazon", "Flipkart"}

    def test_preserves_different_products(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [
            _snap("DERMATOUCH Sunscreen SPF 50 100ml", marketplace="Amazon"),
            _snap("DERMATOUCH Face Wash 150ml", marketplace="Amazon"),
            _snap("DERMATOUCH Vitamin C Serum 30ml", marketplace="Amazon"),
        ]
        result = normalizer.normalize(snaps)
        assert len(result) == 3

    def test_sku_starts_with_brand_code(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen SPF 50 100ml")]
        result = normalizer.normalize(snaps)
        assert result[0].sku.startswith("DE-")

    def test_sku_deterministic(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen SPF 50 100ml")]
        r1 = normalizer.normalize(snaps)
        r2 = normalizer.normalize(snaps)
        assert r1[0].sku == r2[0].sku

    def test_picks_longest_name(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [
            _snap("Sunscreen", marketplace="Amazon"),
            _snap(
                "DERMATOUCH Salicylic Acid 2% Face Wash for Acne & Oil Control 150ml",
                marketplace="Flipkart",
            ),
        ]
        result = normalizer.normalize(snaps)
        assert len(result) == 2  # different categories

    def test_multi_marketplace_grouping(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [
            _snap("Dermatouch SPF 50 Sunscreen 100ml", marketplace="Amazon", price=312),
            _snap("Dermatouch Sunscreen SPF50 100 ml", marketplace="Flipkart", price=299),
            _snap("DERMATOUCH SPF 50 Sunscreen Gel 100ml", marketplace="Nykaa", price=320),
        ]
        result = normalizer.normalize(snaps)
        assert len(result) == 1
        assert len(result[0].marketplaces) == 3
        prices = {ref.selling_price for ref in result[0].marketplaces}
        assert prices == {312, 299, 320}

    def test_confidence_always_one(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen 100ml")]
        result = normalizer.normalize(snaps)
        assert result[0].confidence == 1.0

    def test_size_extracted(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen 100ml")]
        result = normalizer.normalize(snaps)
        assert result[0].size is not None

    def test_category_extracted(self) -> None:
        normalizer = RuleBasedNormalizer("Dermatouch")
        snaps = [_snap("DERMATOUCH Sunscreen SPF 50 100ml")]
        result = normalizer.normalize(snaps)
        assert result[0].category == "Sunscreen"


# ---------------------------------------------------------------------------
# Integration with NormalizationPipeline
# ---------------------------------------------------------------------------


class TestNormalizationPipelineRuleBased:
    def test_pipeline_uses_rule_based_without_client(self) -> None:
        from src.pipeline.normalization_pipeline import NormalizationPipeline

        pipeline = NormalizationPipeline(claude_client=None)
        snaps = [
            _snap("DERMATOUCH Sunscreen SPF50 100ml", marketplace="Amazon"),
            _snap("Dermatouch Sunscreen SPF 50 100 ml", marketplace="Flipkart"),
        ]
        result = pipeline.run(snaps, brand="Dermatouch")
        assert len(result) == 1
        assert result[0].brand == "Dermatouch"
        assert len(result[0].marketplaces) == 2

    def test_pipeline_empty_returns_empty(self) -> None:
        from src.pipeline.normalization_pipeline import NormalizationPipeline

        pipeline = NormalizationPipeline(claude_client=None)
        assert pipeline.run([], brand="Dermatouch") == []
