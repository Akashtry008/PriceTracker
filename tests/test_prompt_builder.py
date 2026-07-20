"""Unit tests for PromptBuilder."""

from __future__ import annotations

from src.ai.prompt_builder import PromptBuilder


class TestNormalizationPrompts:
    """Tests for normalization system and user prompts."""

    def test_system_contains_brand(self) -> None:
        prompt = PromptBuilder.normalization_system("Dermatouch")
        assert "Dermatouch" in prompt

    def test_system_requires_json_output(self) -> None:
        prompt = PromptBuilder.normalization_system("Brand")
        assert "products" in prompt
        assert "canonical_name" in prompt
        assert "confidence" in prompt

    def test_user_contains_snapshots_text(self) -> None:
        msg = PromptBuilder.normalization_user(
            "[1] Marketplace: Amazon", "Dermatouch"
        )
        assert "[1] Marketplace: Amazon" in msg
        assert "Dermatouch" in msg

    def test_user_contains_instructions(self) -> None:
        msg = PromptBuilder.normalization_user("data", "Brand")
        assert "normalized JSON" in msg


class TestBrandValidationPrompts:
    """Tests for brand validation prompts."""

    def test_system_returns_string(self) -> None:
        prompt = PromptBuilder.brand_validation_system()
        assert isinstance(prompt, str)
        assert "is_match" in prompt

    def test_user_contains_product_name(self) -> None:
        msg = PromptBuilder.brand_validation_user(
            "Dermatouch Sunscreen 100ml", "Dermatouch", "Amazon"
        )
        assert "Dermatouch Sunscreen 100ml" in msg
        assert "Dermatouch" in msg
        assert "Amazon" in msg


class TestAlertPrompts:
    """Tests for alert generation prompts."""

    def test_system_returns_string(self) -> None:
        prompt = PromptBuilder.alert_generation_system()
        assert isinstance(prompt, str)
        assert "alerts" in prompt

    def test_user_contains_product_data(self) -> None:
        msg = PromptBuilder.alert_generation_user('{"price": 500}')
        assert '{"price": 500}' in msg
