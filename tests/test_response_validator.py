"""Unit tests for ResponseValidator."""

from __future__ import annotations

import pytest

from src.ai.response_validator import ResponseValidator


class TestValidateNormalization:
    """Tests for ResponseValidator.validate_normalization()."""

    def setup_method(self) -> None:
        self.validator = ResponseValidator()

    def test_valid_response(self) -> None:
        raw = {
            "products": [
                {
                    "canonical_name": "Dermatouch Sunscreen SPF 50",
                    "brand": "Dermatouch",
                    "size": "100ml",
                    "variant": "SPF 50",
                    "category": "Sunscreen",
                    "confidence": 0.9,
                    "product_ids": ["B001", "FSN001"],
                }
            ]
        }
        result = self.validator.validate_normalization(raw)
        assert len(result.products) == 1
        assert result.products[0].brand == "Dermatouch"

    def test_missing_products_key(self) -> None:
        with pytest.raises(ValueError, match="missing 'products' key"):
            self.validator.validate_normalization({"data": []})

    def test_empty_products_list(self) -> None:
        with pytest.raises(ValueError, match="non-empty list"):
            self.validator.validate_normalization({"products": []})

    def test_products_not_list(self) -> None:
        with pytest.raises(ValueError, match="non-empty list"):
            self.validator.validate_normalization({"products": "not a list"})

    def test_invalid_group_dropped_valid_kept(self) -> None:
        raw = {
            "products": [
                {
                    "canonical_name": "",
                    "brand": "Brand",
                    "product_ids": [],
                },
                {
                    "canonical_name": "Valid Product",
                    "brand": "Brand",
                    "product_ids": ["ID1"],
                },
            ]
        }
        result = self.validator.validate_normalization(raw)
        assert len(result.products) == 1
        assert result.products[0].canonical_name == "Valid Product"

    def test_all_groups_invalid_raises(self) -> None:
        raw = {
            "products": [
                {"canonical_name": "", "brand": "", "product_ids": []},
            ]
        }
        with pytest.raises(ValueError, match="All product groups"):
            self.validator.validate_normalization(raw)

    def test_multiple_valid_groups(self) -> None:
        raw = {
            "products": [
                {
                    "canonical_name": "Product A",
                    "brand": "Brand",
                    "product_ids": ["ID1"],
                },
                {
                    "canonical_name": "Product B",
                    "brand": "Brand",
                    "size": "50ml",
                    "product_ids": ["ID2", "ID3"],
                },
            ]
        }
        result = self.validator.validate_normalization(raw)
        assert len(result.products) == 2
        assert result.products[1].size == "50ml"
