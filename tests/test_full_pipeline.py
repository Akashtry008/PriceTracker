"""Tests for FullPipeline orchestration."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.pipeline_run import PipelineRun, RunStatus
from src.models.product_snapshot import ProductSnapshot
from src.pipeline.full_pipeline import FullPipeline


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _settings(**overrides) -> MagicMock:
    s = MagicMock()
    s.brand_name = "Dermatouch"
    s.database_path = ":memory:"
    s.normalized_csv_path = "/tmp/norm.csv"
    s.normalized_json_path = "/tmp/norm.json"
    s.data_dir = MagicMock()
    s.data_dir.parent = MagicMock()
    s.normalization_batch_size = 20
    s.google_credentials_filename = "credentials.json"
    s.google_spreadsheet_title = "Test Dashboard"
    s.google_drive_folder_id = None
    s.email_enabled = False
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


def _normalized(sku: str = "DT-SUN") -> NormalizedProduct:
    return NormalizedProduct(
        sku=sku,
        canonical_name="Test Product",
        brand="Dermatouch",
        marketplaces=[
            MarketplaceRef(
                marketplace="Amazon",
                product_id="B001",
                product_url="https://amazon.in/dp/B001",
                selling_price=499.0,
                in_stock=True,
            )
        ],
    )


def _event() -> ChangeEvent:
    return ChangeEvent(
        sku="DT-SUN",
        run_id=1,
        event_type=EventType.PRICE_DROP,
        severity=Severity.MEDIUM,
        old_value="599",
        new_value="499",
        marketplace="Amazon",
    )


def _completed_run(**overrides) -> PipelineRun:
    defaults = dict(
        id=1,
        status=RunStatus.COMPLETED,
        normalized_products=10,
        marketplaces_processed=2,
        duration_ms=120_000,
        claude_model="claude-sonnet-4-20250514",
        app_version="1.0.0",
    )
    defaults.update(overrides)
    return PipelineRun(**defaults)


def _mock_comparison_context():
    """Context manager patches for ComparisonPipeline._run_comparison."""
    mock_sqlite = MagicMock()
    mock_sqlite.__enter__ = MagicMock(return_value=MagicMock())
    mock_sqlite.__exit__ = MagicMock(return_value=False)

    mock_repo_cls = MagicMock()
    mock_repo = MagicMock()
    mock_repo.get_latest_completed.return_value = _completed_run()
    mock_repo_cls.return_value = mock_repo

    from contextlib import ExitStack

    stack = ExitStack()
    stack.enter_context(
        patch("src.storage.sqlite_client.SQLiteClient", return_value=mock_sqlite)
    )
    stack.enter_context(
        patch(
            "src.storage.repositories.pipeline_run_repository.PipelineRunRepository",
            return_value=mock_repo,
        )
    )
    return stack


# ---------------------------------------------------------------------------
# FullPipeline.run() — skip_browser mode
# ---------------------------------------------------------------------------


class TestFullPipelineSkipBrowser:
    """Tests for FullPipeline in skip_browser mode."""

    @patch("src.pipeline.full_pipeline.NormalizationPipeline")
    @patch("src.pipeline.full_pipeline.ComparisonPipeline")
    def test_success_with_skip_browser(
        self, mock_comparison_cls: MagicMock, mock_norm_cls: MagicMock
    ) -> None:
        mock_norm = MagicMock()
        mock_norm.run.return_value = [_normalized()]
        mock_norm_cls.return_value = mock_norm

        mock_comp = MagicMock()
        mock_comp.run.return_value = [_event()]
        mock_comparison_cls.return_value = mock_comp

        pipeline = FullPipeline(
            settings=_settings(),
            skip_browser=True,
            skip_sheets=True,
            skip_email=True,
        )

        with _mock_comparison_context():
            result = pipeline.run()

        assert result["status"] == "success"
        assert result["normalized_products"] == 1
        assert result["change_events"] == 1
        assert result["duration_seconds"] > 0

    def test_to_json_output(self) -> None:
        pipeline = FullPipeline(skip_browser=True, skip_sheets=True, skip_email=True)
        result = {
            "status": "success",
            "run_id": "2026-07-19T10:00:00Z",
            "products_discovered": 0,
            "products_scraped": 0,
            "normalized_products": 5,
            "change_events": 2,
            "email_sent": False,
            "google_sheet_updated": False,
            "duration_seconds": 1.5,
            "phases": [],
            "errors": [],
        }
        json_str = pipeline.to_json(result)
        parsed = json.loads(json_str)
        assert parsed["status"] == "success"
        assert parsed["normalized_products"] == 5

    @patch("src.pipeline.full_pipeline.NormalizationPipeline")
    @patch("src.pipeline.full_pipeline.ComparisonPipeline")
    def test_normalization_failure_falls_back_to_rule_based(
        self, mock_comp_cls: MagicMock, mock_norm_cls: MagicMock
    ) -> None:
        mock_norm = MagicMock()
        mock_norm.run.side_effect = RuntimeError("Claude API down")
        mock_norm_cls.return_value = mock_norm

        mock_comp = MagicMock()
        mock_comp.run.return_value = []
        mock_comp_cls.return_value = mock_comp

        pipeline = FullPipeline(
            settings=_settings(),
            skip_browser=True,
            skip_sheets=True,
            skip_email=True,
        )

        with _mock_comparison_context():
            result = pipeline.run()

        norm_phases = [p for p in result["phases"] if p["name"] == "normalization"]
        assert len(norm_phases) == 1
        assert norm_phases[0]["status"] == "success"
        assert norm_phases[0].get("mode") == "rule_based_fallback"


# ---------------------------------------------------------------------------
# FullPipeline — phase tracking
# ---------------------------------------------------------------------------


class TestFullPipelinePhaseTracking:
    """Tests for phase result tracking."""

    @patch("src.pipeline.full_pipeline.NormalizationPipeline")
    @patch("src.pipeline.full_pipeline.ComparisonPipeline")
    def test_phases_recorded(
        self, mock_comp_cls: MagicMock, mock_norm_cls: MagicMock
    ) -> None:
        mock_norm = MagicMock()
        mock_norm.run.return_value = [_normalized()]
        mock_norm_cls.return_value = mock_norm

        mock_comp = MagicMock()
        mock_comp.run.return_value = []
        mock_comp_cls.return_value = mock_comp

        pipeline = FullPipeline(
            settings=_settings(),
            skip_browser=True,
            skip_sheets=True,
            skip_email=True,
        )

        with _mock_comparison_context():
            result = pipeline.run()

        phase_names = [p["name"] for p in result["phases"]]
        assert "normalization" in phase_names
        assert "comparison" in phase_names

    def test_sheets_skipped_when_no_credentials(self) -> None:
        settings = _settings()
        # Make data_dir.parent / "credentials.json" return a path that doesn't exist
        fake_creds = MagicMock(spec=Path)
        fake_creds.exists.return_value = False
        settings.data_dir.parent.__truediv__ = MagicMock(return_value=fake_creds)

        pipeline = FullPipeline(
            settings=settings,
            skip_browser=True,
            skip_sheets=False,
            skip_email=True,
        )
        result: dict = {"errors": []}

        pipeline._run_sheets(_completed_run(), [], result)

        sheets_phases = [
            p for p in pipeline._phases if p["name"] == "google_sheets"
        ]
        assert len(sheets_phases) == 1
        assert sheets_phases[0]["status"] == "skipped"

    def test_email_skipped_when_disabled(self) -> None:
        pipeline = FullPipeline(
            settings=_settings(email_enabled=False),
            skip_browser=True,
            skip_sheets=True,
            skip_email=False,
        )
        result: dict = {"errors": []}

        pipeline._run_email(_completed_run(), [], None, result)

        email_phases = [
            p for p in pipeline._phases if p["name"] == "email"
        ]
        assert len(email_phases) == 1
        assert email_phases[0]["status"] == "skipped"


# ---------------------------------------------------------------------------
# FullPipeline — JSON contract
# ---------------------------------------------------------------------------


class TestJsonContract:
    """Verify the JSON output matches the n8n contract."""

    @patch("src.pipeline.full_pipeline.NormalizationPipeline")
    @patch("src.pipeline.full_pipeline.ComparisonPipeline")
    def test_json_has_required_keys(
        self, mock_comp_cls: MagicMock, mock_norm_cls: MagicMock
    ) -> None:
        mock_norm = MagicMock()
        mock_norm.run.return_value = []
        mock_norm_cls.return_value = mock_norm

        mock_comp = MagicMock()
        mock_comp.run.return_value = []
        mock_comp_cls.return_value = mock_comp

        pipeline = FullPipeline(
            settings=_settings(),
            skip_browser=True,
            skip_sheets=True,
            skip_email=True,
        )

        with _mock_comparison_context():
            result = pipeline.run()

        required_keys = [
            "status",
            "run_id",
            "marketplaces",
            "products_discovered",
            "products_scraped",
            "normalized_products",
            "change_events",
            "email_sent",
            "google_sheet_updated",
            "duration_seconds",
            "phases",
            "errors",
        ]
        for key in required_keys:
            assert key in result, f"Missing key: {key}"

    @patch("src.pipeline.full_pipeline.NormalizationPipeline")
    @patch("src.pipeline.full_pipeline.ComparisonPipeline")
    def test_json_is_valid(
        self, mock_comp_cls: MagicMock, mock_norm_cls: MagicMock
    ) -> None:
        mock_norm = MagicMock()
        mock_norm.run.return_value = []
        mock_norm_cls.return_value = mock_norm

        mock_comp = MagicMock()
        mock_comp.run.return_value = []
        mock_comp_cls.return_value = mock_comp

        pipeline = FullPipeline(
            settings=_settings(),
            skip_browser=True,
            skip_sheets=True,
            skip_email=True,
        )

        with _mock_comparison_context():
            result = pipeline.run()

        json_str = pipeline.to_json(result)
        parsed = json.loads(json_str)
        assert isinstance(parsed, dict)
        assert "status" in parsed
