"""Tests for SubjectGenerator."""

from __future__ import annotations

import pytest

from src.email.email_models import EmailSummary
from src.email.subject_generator import SubjectGenerator


class TestSubjectGenerator:
    """Tests for SubjectGenerator.generate()."""

    def setup_method(self) -> None:
        self.gen = SubjectGenerator("Dermatouch")

    def test_no_events(self) -> None:
        summary = EmailSummary(total_events=0)
        assert self.gen.generate(summary) == "Dermatouch Tracker | No Changes Detected"

    def test_price_drops_only(self) -> None:
        summary = EmailSummary(total_events=3, price_drops=3)
        result = self.gen.generate(summary)
        assert "3 Price Drops" in result
        assert result.startswith("Dermatouch Price Tracker |")

    def test_single_price_drop(self) -> None:
        summary = EmailSummary(total_events=1, price_drops=1)
        result = self.gen.generate(summary)
        assert "1 Price Drop" in result
        assert "Drops" not in result

    def test_price_increases(self) -> None:
        summary = EmailSummary(total_events=2, price_increases=2)
        result = self.gen.generate(summary)
        assert "2 Price Increases" in result

    def test_stock_changes(self) -> None:
        summary = EmailSummary(total_events=5, stock_changes=5)
        result = self.gen.generate(summary)
        assert "5 Stock Changes" in result

    def test_new_products(self) -> None:
        summary = EmailSummary(total_events=1, new_products=1)
        result = self.gen.generate(summary)
        assert "1 New Product" in result

    def test_removed_products(self) -> None:
        summary = EmailSummary(total_events=2, removed_products=2)
        result = self.gen.generate(summary)
        assert "2 Removed" in result

    def test_mixed_events(self) -> None:
        summary = EmailSummary(
            total_events=8,
            price_drops=5,
            price_increases=1,
            stock_changes=2,
        )
        result = self.gen.generate(summary)
        assert "5 Price Drops" in result
        assert "1 Price Increase" in result
        assert "2 Stock Changes" in result

    def test_generic_fallback(self) -> None:
        summary = EmailSummary(total_events=3)
        result = self.gen.generate(summary)
        assert "3 Changes" in result

    def test_single_generic_change(self) -> None:
        summary = EmailSummary(total_events=1)
        result = self.gen.generate(summary)
        assert "1 Change" in result
        assert "Changes" not in result

    def test_brand_name_in_subject(self) -> None:
        gen = SubjectGenerator("TestBrand")
        summary = EmailSummary(total_events=0)
        result = gen.generate(summary)
        assert result.startswith("TestBrand")
