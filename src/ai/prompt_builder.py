"""Centralized prompt templates for all Claude LLM interactions.

All prompts live here — never hardcoded elsewhere. Supports:
- Product normalization (Phase 4)
- Brand validation (future)
- Alert generation (future)
"""

from __future__ import annotations


class PromptBuilder:
    """Factory for system/user prompt pairs.

    Each public method returns a ``(system_prompt, user_message)`` tuple
    ready to pass to ``ClaudeClient.chat_json()``.
    """

    # ── Normalization ────────────────────────────────────────────────

    @staticmethod
    def normalization_system(brand: str) -> str:
        """Return the system prompt for product normalization.

        Args:
            brand: The brand name used to scope the normalization context.

        Returns:
            System prompt string.
        """
        return (
            "You are an expert e-commerce product normalization engine.\n\n"
            "TASK: Given a list of product listings scraped from multiple "
            "Indian e-commerce marketplaces, group listings that refer to the "
            "same physical product and extract canonical attributes.\n\n"
            "BRAND CONTEXT: All products belong to the brand '{brand}'.\n\n"
            "RULES:\n"
            "1. Group listings that are the SAME physical product across "
            "marketplaces (same size, variant, and formulation).\n"
            "2. Use the product name, size info, and variant keywords to "
            "match products. Ignore marketplace-specific prefixes/suffixes.\n"
            "3. Extract: canonical_name, brand, size (e.g. '100ml'), "
            "variant (e.g. 'SPF 50'), category (e.g. 'Sunscreen').\n"
            "4. Assign a confidence score (0.0–1.0) for each group:\n"
            "   - 1.0 = exact match (identical size, variant, name)\n"
            "   - 0.8 = high confidence (minor name differences)\n"
            "   - 0.6 = moderate (size matches but variant unclear)\n"
            "   - 0.4 = low (similar product but uncertain match)\n"
            "5. If a listing cannot be confidently matched, create a "
            "standalone group with confidence < 0.6.\n"
            "6. Return ONLY valid JSON — no markdown, no commentary.\n\n"
            "OUTPUT FORMAT:\n"
            "{{\n"
            '  "products": [\n'
            "    {{\n"
            '      "canonical_name": "string",\n'
            '      "brand": "string",\n'
            '      "size": "string or null",\n'
            '      "variant": "string or null",\n'
            '      "category": "string or null",\n'
            '      "confidence": float,\n'
            '      "product_ids": ["list of matching product_id values"]\n'
            "    }}\n"
            "  ]\n"
            "}}"
        ).format(brand=brand)

    @staticmethod
    def normalization_user(snapshots_text: str, brand: str) -> str:
        """Return the user message for product normalization.

        Args:
            snapshots_text: Pre-formatted snapshot text from
                ``ClaudeRequest.to_text()``.
            brand: Brand name for context.

        Returns:
            User message string.
        """
        return (
            f"Brand: {brand}\n\n"
            f"Product listings to normalize:\n\n"
            f"{snapshots_text}\n\n"
            "Group these listings by physical product and return the "
            "normalized JSON output."
        )

    # ── Brand validation (future) ────────────────────────────────────

    @staticmethod
    def brand_validation_system() -> str:
        """Return the system prompt for brand name validation.

        Returns:
            System prompt string.
        """
        return (
            "You are a product data quality analyst.\n\n"
            "Given a product name and marketplace context, determine "
            "whether the listed brand matches the expected brand.\n\n"
            "Return ONLY valid JSON:\n"
            '{{"is_match": bool, "confidence": float, "reason": "string"}}'
        )

    @staticmethod
    def brand_validation_user(
        product_name: str, expected_brand: str, marketplace: str
    ) -> str:
        """Return the user message for brand validation.

        Args:
            product_name: Full product listing name.
            expected_brand: Brand name expected.
            marketplace: Marketplace source.

        Returns:
            User message string.
        """
        return (
            f"Marketplace: {marketplace}\n"
            f"Product name: {product_name}\n"
            f"Expected brand: {expected_brand}\n\n"
            "Does this product belong to the expected brand?"
        )

    # ── Alert generation (future) ────────────────────────────────────

    @staticmethod
    def alert_generation_system() -> str:
        """Return the system prompt for price/stock alert generation.

        Returns:
            System prompt string.
        """
        return (
            "You are an e-commerce monitoring assistant.\n\n"
            "Given product price history and current state, determine if "
            "any alerts should be generated (price drop, back in stock, "
            "new listing, etc.).\n\n"
            "Return ONLY valid JSON:\n"
            '{{"alerts": [{{"type": "string", "severity": "string", '
            '"message": "string"}}]}}'
        )

    @staticmethod
    def alert_generation_user(product_data: str) -> str:
        """Return the user message for alert generation.

        Args:
            product_data: JSON string of product data to analyze.

        Returns:
            User message string.
        """
        return (
            f"Product data:\n{product_data}\n\n"
            "Analyze this data and generate any relevant alerts."
        )
