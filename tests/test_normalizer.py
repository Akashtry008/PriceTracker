"""Unit tests for ProductNormalizer, ClaudeClient, and NormalizationPipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.ai.claude_client import ClaudeClient
from src.ai.normalizer import ProductNormalizer
from src.models.normalized_product import NormalizedProduct
from src.models.product_snapshot import ProductSnapshot, StockStatus
from src.pipeline.normalization_pipeline import NormalizationPipeline


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _snapshot(
    marketplace: str = "Amazon",
    product_id: str = "B001",
    name: str = "Dermatouch Sunscreen SPF 50 100ml",
    price: float = 549.0,
    stock: StockStatus = StockStatus.IN_STOCK,
) -> ProductSnapshot:
    return ProductSnapshot(
        marketplace=marketplace,
        product_id=product_id,
        product_name=name,
        product_url=f"https://{marketplace.lower()}.in/dp/{product_id}",
        selling_price=price,
        stock_status=stock,
        currency="INR",
    )


def _claude_response() -> dict:
    return {
        "products": [
            {
                "canonical_name": "Dermatouch Sunscreen SPF 50 100ml",
                "brand": "Dermatouch",
                "size": "100ml",
                "variant": "SPF 50",
                "category": "Sunscreen",
                "confidence": 0.9,
                "product_ids": ["B001", "FSN001"],
            }
        ]
    }


# ---------------------------------------------------------------------------
# ClaudeClient
# ---------------------------------------------------------------------------


class TestClaudeClient:
    """Tests for ClaudeClient initialization and chat_json."""

    def test_empty_api_key_raises(self) -> None:
        with pytest.raises(ValueError, match="API key is required"):
            ClaudeClient(api_key="")

    @patch("src.ai.claude_client.Anthropic")
    def test_chat_json_returns_parsed_dict(self, mock_anthropic: MagicMock) -> None:
        import json

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(_claude_response()))]
        mock_anthropic.return_value.messages.create.return_value = mock_response

        client = ClaudeClient(api_key="test-key", max_retries=0)
        result = client.chat_json("system", "user")
        assert result["products"][0]["brand"] == "Dermatouch"

    @patch("src.ai.claude_client.Anthropic")
    def test_chat_json_retries_on_invalid_json(self, mock_anthropic: MagicMock) -> None:
        import json

        invalid_resp = MagicMock()
        invalid_resp.content = [MagicMock(text="not json at all")]
        valid_resp = MagicMock()
        valid_resp.content = [MagicMock(text=json.dumps(_claude_response()))]

        mock_anthropic.return_value.messages.create.side_effect = [
            invalid_resp,
            valid_resp,
        ]

        client = ClaudeClient(api_key="test-key", max_retries=1)
        result = client.chat_json("system", "user")
        assert "products" in result

    @patch("src.ai.claude_client.Anthropic")
    def test_chat_json_raises_after_max_retries(self, mock_anthropic: MagicMock) -> None:
        import json

        invalid_resp = MagicMock()
        invalid_resp.content = [MagicMock(text="not json")]
        mock_anthropic.return_value.messages.create.return_value = invalid_resp

        client = ClaudeClient(api_key="test-key", max_retries=1)
        with pytest.raises(ValueError, match="Failed to get valid JSON"):
            client.chat_json("system", "user")


# ---------------------------------------------------------------------------
# ProductNormalizer
# ---------------------------------------------------------------------------


class TestProductNormalizer:
    """Tests for ProductNormalizer.normalize() and helpers."""

    def test_generate_sku_deterministic(self) -> None:
        sku1 = ProductNormalizer._generate_sku("Sunscreen SPF 50", "Dermatouch")
        sku2 = ProductNormalizer._generate_sku("Sunscreen SPF 50", "Dermatouch")
        assert sku1 == sku2
        assert len(sku1) >= 5

    def test_generate_sku_semantic_format(self) -> None:
        sku = ProductNormalizer._generate_sku("Sunscreen SPF 50 100ml", "Dermatouch")
        assert "-" in sku
        assert sku == sku.upper()

    def test_generate_sku_different_inputs(self) -> None:
        sku1 = ProductNormalizer._generate_sku("Product A", "Brand")
        sku2 = ProductNormalizer._generate_sku("Product B", "Brand")
        assert sku1 != sku2

    def test_empty_snapshots_raises(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        normalizer = ProductNormalizer(mock_client, batch_size=10)
        with pytest.raises(ValueError, match="empty snapshot list"):
            normalizer.normalize([], "Brand")

    def test_normalize_calls_claude(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.return_value = _claude_response()

        normalizer = ProductNormalizer(mock_client, batch_size=10)
        snapshots = [_snapshot(), _snapshot(marketplace="Flipkart", product_id="FSN001")]

        results = normalizer.normalize(snapshots, "Dermatouch")
        mock_client.chat_json.assert_called_once()
        assert len(results) == 1
        assert isinstance(results[0], NormalizedProduct)
        assert results[0].brand == "Dermatouch"
        assert len(results[0].marketplaces) == 2

    def test_normalize_skips_failed_batch(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.side_effect = ValueError("API error")

        normalizer = ProductNormalizer(mock_client, batch_size=5)
        snapshots = [_snapshot()]

        results = normalizer.normalize(snapshots, "Brand")
        assert results == []

    def test_normalize_multi_batch(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.return_value = _claude_response()

        normalizer = ProductNormalizer(mock_client, batch_size=1)
        snapshots = [_snapshot(), _snapshot(marketplace="Flipkart", product_id="FSN001")]

        results = normalizer.normalize(snapshots, "Dermatouch")
        assert mock_client.chat_json.call_count == 2
        assert len(results) >= 1

    def test_deduplication(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.return_value = _claude_response()

        normalizer = ProductNormalizer(mock_client, batch_size=100)
        snapshots = [_snapshot(), _snapshot()]

        results = normalizer.normalize(snapshots, "Dermatouch")
        skus = [r.sku for r in results]
        assert len(skus) == len(set(skus))


# ---------------------------------------------------------------------------
# NormalizationPipeline
# ---------------------------------------------------------------------------


class TestNormalizationPipeline:
    """Tests for NormalizationPipeline.run()."""

    def test_empty_snapshots_returns_early(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        pipeline = NormalizationPipeline(mock_client)
        results = pipeline.run([], "Brand")
        assert results == []
        mock_client.chat_json.assert_not_called()

    def test_pipeline_with_snapshots(self, tmp_path: Path) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.return_value = _claude_response()

        pipeline = NormalizationPipeline(mock_client)
        snapshots = [_snapshot()]

        csv_path = tmp_path / "test.csv"
        json_path = tmp_path / "test.json"

        results = pipeline.run(
            snapshots, "Dermatouch", csv_path=csv_path, json_path=json_path
        )
        assert len(results) == 1
        assert csv_path.exists()
        assert json_path.exists()

    def test_pipeline_without_export(self) -> None:
        mock_client = MagicMock(spec=ClaudeClient)
        mock_client.chat_json.return_value = _claude_response()

        pipeline = NormalizationPipeline(mock_client)
        snapshots = [_snapshot()]

        results = pipeline.run(snapshots, "Dermatouch")
        assert len(results) == 1
