"""Tests for TemplateEngine and HtmlRenderer."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.email.email_models import (
    DashboardLink,
    EmailDigest,
    EmailSection,
    EmailSummary,
)
from src.email.html_renderer import HtmlRenderer
from src.email.template_engine import TemplateEngine

ASSETS_DIR = Path(__file__).resolve().parent.parent / "src" / "email" / "assets"


@pytest.fixture
def engine() -> TemplateEngine:
    return TemplateEngine(ASSETS_DIR)


@pytest.fixture
def renderer(engine: TemplateEngine) -> HtmlRenderer:
    return HtmlRenderer(engine)


def _minimal_digest(**overrides) -> EmailDigest:
    defaults = dict(
        brand_name="Dermatouch",
        subject="Test Subject",
        summary=EmailSummary(total_events=0),
        sections=[],
    )
    defaults.update(overrides)
    return EmailDigest(**defaults)


class TestTemplateEngine:
    """Tests for TemplateEngine.render()."""

    def test_render_returns_string(self, engine: TemplateEngine) -> None:
        html = engine.render("base_template.html", {"subject": "Test"})
        assert isinstance(html, str)
        assert len(html) > 0

    def test_render_containsDOCTYPE(self, engine: TemplateEngine) -> None:
        html = engine.render("base_template.html", {"subject": "Test"})
        assert "<!DOCTYPE html>" in html

    def test_render_contains_subject(self, engine: TemplateEngine) -> None:
        html = engine.render("base_template.html", {"subject": "My Subject"})
        assert "My Subject" in html


class TestHtmlRenderer:
    """Tests for HtmlRenderer.render()."""

    def test_render_returns_html(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest()
        html = renderer.render(digest)
        assert isinstance(html, str)
        assert "<!DOCTYPE html>" in html

    def test_render_contains_brand(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(brand_name="TestBrand")
        html = renderer.render(digest)
        assert "TestBrand" in html

    def test_render_contains_run_id(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(run_id=42)
        html = renderer.render(digest)
        assert "42" in html

    def test_render_contains_timestamp(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(run_timestamp="18 Jul 2026, 14:30 UTC")
        html = renderer.render(digest)
        assert "18 Jul 2026" in html

    def test_render_contains_duration(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(run_duration="2m 34s")
        html = renderer.render(digest)
        assert "2m 34s" in html

    def test_render_empty_sections_shows_no_changes(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest()
        html = renderer.render(digest)
        assert "No Changes Detected" in html

    def test_render_sections_appear(self, renderer: HtmlRenderer) -> None:
        section = EmailSection(
            title="Price Drops",
            icon="💲",
            events=[
                {"sku": "DT-SUN", "product": "DT-SUN", "old_value": "599",
                 "new_value": "499", "marketplace": "Amazon", "severity": "MEDIUM",
                 "event_type": "PRICE_DROP"},
            ],
        )
        digest = _minimal_digest(
            summary=EmailSummary(total_events=1, price_drops=1),
            sections=[section],
        )
        html = renderer.render(digest)
        assert "Price Drops" in html
        assert "DT-SUN" in html
        assert "499" in html

    def test_render_dashboard_cta(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(
            dashboard=DashboardLink(url="https://sheets.google.com/d/abc"),
        )
        html = renderer.render(digest)
        assert "https://sheets.google.com/d/abc" in html
        assert "Open Google Dashboard" in html

    def test_render_no_dashboard(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(dashboard=None)
        html = renderer.render(digest)
        assert "Open Google Dashboard" not in html

    def test_render_summary_cards(self, renderer: HtmlRenderer) -> None:
        summary = EmailSummary(
            total_products=248,
            price_drops=8,
            stock_changes=2,
            new_products=1,
        )
        digest = _minimal_digest(summary=summary)
        html = renderer.render(digest)
        assert "248" in html
        assert "8" in html

    def test_render_severity_color(self, renderer: HtmlRenderer) -> None:
        section = EmailSection(
            title="Price Drops",
            icon="💲",
            events=[
                {"sku": "X", "product": "X", "old_value": "100",
                 "new_value": "50", "marketplace": "Amazon", "severity": "CRITICAL",
                 "event_type": "PRICE_DROP"},
            ],
        )
        digest = _minimal_digest(
            summary=EmailSummary(total_events=1, price_drops=1),
            sections=[section],
        )
        html = renderer.render(digest)
        assert "CRITICAL" in html

    def test_render_footer_metadata(self, renderer: HtmlRenderer) -> None:
        digest = _minimal_digest(
            claude_model="claude-sonnet-4-20250514",
            app_version="2.0.0",
            git_commit="abc123456789",
        )
        html = renderer.render(digest)
        assert "claude-sonnet-4-20250514" in html
        assert "v2.0.0" in html
        assert "abc12345" in html
