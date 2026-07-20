"""Tests for EmailPipeline."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.email.email_sender import SmtpConfig
from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.pipeline_run import PipelineRun, RunStatus
from src.pipeline.email_pipeline import EmailPipeline

ASSETS_DIR = Path(__file__).resolve().parent.parent / "src" / "email" / "assets"


def _run(**overrides) -> PipelineRun:
    defaults = dict(
        id=1,
        status=RunStatus.COMPLETED,
        marketplaces_processed=2,
        normalized_products=50,
        duration_ms=120_000,
        claude_model="claude-sonnet-4-20250514",
        app_version="1.0.0",
    )
    defaults.update(overrides)
    return PipelineRun(**defaults)


def _event(event_type: EventType = EventType.PRICE_DROP) -> ChangeEvent:
    return ChangeEvent(
        sku="DT-SUN",
        run_id=1,
        event_type=event_type,
        severity=Severity.MEDIUM,
        old_value="599",
        new_value="499",
        marketplace="Amazon",
    )


class TestEmailPipeline:
    """Tests for EmailPipeline.run()."""

    def test_saves_sample_html(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        pipeline.run(_run(), [])

        output = tmp_path / "sample_email.html"
        assert output.exists()
        content = output.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in content
        assert "Dermatouch" in content

    def test_saves_sample_even_when_no_events(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        result = pipeline.run(_run(), [])

        assert result is None
        assert (tmp_path / "sample_email.html").exists()

    def test_returns_none_when_no_events(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        result = pipeline.run(_run(), [])
        assert result is None

    @patch("src.pipeline.email_pipeline.EmailSender")
    def test_sends_when_events_exist(
        self, mock_sender_cls: MagicMock, tmp_path: Path
    ) -> None:
        mock_sender = MagicMock()
        mock_sender.send.return_value = MagicMock(success=True, recipient="a@b.com", error=None)
        mock_sender_cls.return_value = mock_sender

        config = SmtpConfig(
            host="smtp.gmail.com", port=587,
            username="u", password="p", from_email="f@f.com",
        )
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
            smtp_config=config,
            email_to="recipient@test.com",
            email_enabled=True,
        )
        result = pipeline.run(_run(), [_event()])

        assert result is not None
        mock_sender.send.assert_called_once()

    def test_skips_send_when_disabled(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
            email_enabled=False,
        )
        result = pipeline.run(_run(), [_event()])
        assert result is None

    def test_skips_send_when_no_smtp_config(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
            email_enabled=True,
        )
        result = pipeline.run(_run(), [_event()])
        assert result is None

    def test_skips_send_when_no_recipient(self, tmp_path: Path) -> None:
        config = SmtpConfig(
            host="smtp.gmail.com", port=587,
            username="u", password="p", from_email="f@f.com",
        )
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
            smtp_config=config,
            email_enabled=True,
        )
        result = pipeline.run(_run(), [_event()])
        assert result is None

    def test_html_contains_event_data(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        pipeline.run(_run(), [_event()])

        content = (tmp_path / "sample_email.html").read_text(encoding="utf-8")
        assert "DT-SUN" in content
        assert "499" in content
        assert "Price Drops" in content

    def test_dashboard_url_in_html(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        pipeline.run(_run(), [_event()], dashboard_url="https://sheets.google.com/d/xyz")

        content = (tmp_path / "sample_email.html").read_text(encoding="utf-8")
        assert "https://sheets.google.com/d/xyz" in content

    def test_multiple_sections(self, tmp_path: Path) -> None:
        pipeline = EmailPipeline(
            brand_name="Dermatouch",
            template_dir=ASSETS_DIR,
            output_dir=tmp_path,
        )
        events = [
            _event(EventType.PRICE_DROP),
            ChangeEvent(
                sku="DT-SPF", run_id=1, event_type=EventType.OUT_OF_STOCK,
                severity=Severity.HIGH, old_value="400", marketplace="Flipkart",
            ),
        ]
        pipeline.run(_run(), events)

        content = (tmp_path / "sample_email.html").read_text(encoding="utf-8")
        assert "Price Drops" in content
        assert "Out Of Stock" in content
