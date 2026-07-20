"""Unified pipeline that chains all phases end-to-end.

Phases:
    1. Discovery — find products on marketplaces (requires Playwright)
    2. Scraping — collect prices/stock (requires Playwright)
    3. Normalization — Claude AI deduplication and SKU generation
    4. Comparison — detect changes against historical data (SQLite)
    5. Google Sheets — export dashboard
    6. Email — send notification digest

Browser phases (1–2) are optional when ``skip_browser=True``.
Sheets (5) and Email (6) are optional when credentials are missing.

The pipeline returns a structured result dict suitable for JSON
serialization and n8n consumption.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

from config.settings import Settings, get_settings
from src.marketplace.marketplace_enum import Marketplace
from src.marketplace.marketplace_factory import MarketplaceFactory
from src.models.change_event import ChangeEvent
from src.models.normalized_product import NormalizedProduct
from src.models.pipeline_run import PipelineRun, RunStatus
from src.models.product import Product
from src.models.product_snapshot import ProductSnapshot
from src.pipeline.comparison_pipeline import ComparisonPipeline
from src.pipeline.email_pipeline import EmailPipeline
from src.pipeline.normalization_pipeline import NormalizationPipeline
from src.pipeline.sheets_pipeline import SheetsPipeline
from src.services.snapshot_exporter import SnapshotExporter
from src.utils.browser import BrowserManager
from src.utils.file_handler import ProductFileHandler


class FullPipeline:
    """Orchestrates all six pipeline phases end-to-end.

    Args:
        settings: Application settings (loaded from .env).
        skip_browser: If ``True``, skip Discovery and Scraping.
            Requires pre-existing CSV/JSON data files.
        skip_sheets: If ``True``, skip Google Sheets export.
        skip_email: If ``True``, skip email notification.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        skip_browser: bool = False,
        skip_sheets: bool = False,
        skip_email: bool = False,
    ) -> None:
        self._settings = settings or get_settings()
        self._skip_browser = skip_browser
        self._skip_sheets = skip_sheets
        self._skip_email = skip_email
        self._phases: list[dict[str, Any]] = []

    def run(self) -> dict[str, Any]:
        """Execute the full pipeline and return a structured result.

        Returns:
            Dict with keys matching the n8n JSON contract:
            ``status``, ``run_id``, ``marketplaces``, ``products_discovered``,
            ``products_scraped``, ``normalized_products``, ``change_events``,
            ``email_sent``, ``google_sheet_updated``, ``duration_seconds``,
            ``phases``, ``errors``.
        """
        start_time = time.monotonic()
        logger.info("=== Full Pipeline Starting ===")

        result: dict[str, Any] = {
            "status": "success",
            "run_id": datetime.now(timezone.utc).isoformat(),
            "marketplaces": [mp.value for mp in MarketplaceFactory.supported_marketplaces()],
            "products_discovered": 0,
            "products_scraped": 0,
            "normalized_products": 0,
            "change_events": 0,
            "email_sent": False,
            "google_sheet_updated": False,
            "duration_seconds": 0.0,
            "phases": [],
            "errors": [],
        }

        snapshots: list[ProductSnapshot] = []

        try:
            # Phase 1–2: Discovery + Scraping (browser-dependent)
            if not self._skip_browser:
                snapshots = self._run_browser_phases(result)
            else:
                snapshots = self._load_existing_snapshots(result)
                logger.info("Skipped browser phases. Loaded {} existing snapshots.", len(snapshots))

            # Phase 3: Normalization
            normalized = self._run_normalization(snapshots, result)

            # Phase 4: Comparison (creates PipelineRun in DB)
            current_run, events = self._run_comparison(normalized, result)

            # Phase 5: Google Sheets
            dashboard_url = self._run_sheets(current_run, events, result)

            # Phase 6: Email
            self._run_email(current_run, events, dashboard_url, result)

        except Exception as exc:
            result["status"] = "failure"
            result["errors"].append(f"{type(exc).__name__}: {exc}")
            logger.exception("Pipeline failed: {}", exc)

        result["phases"] = self._phases
        result["duration_seconds"] = round(time.monotonic() - start_time, 2)
        logger.info(
            "Pipeline {} in {:.1f}s",
            result["status"],
            result["duration_seconds"],
        )
        return result

    def to_json(self, result: dict[str, Any]) -> str:
        """Serialize pipeline result to a JSON string.

        Args:
            result: Dict returned by ``run()``.

        Returns:
            Compact JSON string.
        """
        return json.dumps(result, default=str, separators=(",", ":"))

    # ------------------------------------------------------------------
    # Phase 1–2: Browser-dependent (Discovery + Scraping)
    # ------------------------------------------------------------------

    def _run_browser_phases(self, result: dict[str, Any]) -> list[ProductSnapshot]:
        """Run Discovery and Scraping for all supported marketplaces.

        Args:
            result: Mutable result dict to update with phase outcomes.

        Returns:
            Combined list of ProductSnapshot records.
        """
        all_snapshots: list[ProductSnapshot] = []
        total_discovered = 0

        supported = MarketplaceFactory.supported_marketplaces()
        logger.info("Browser phases: processing {} marketplaces", len(supported))

        with BrowserManager(self._settings) as browser:
            for marketplace in supported:
                phase_result = self._run_discovery(
                    marketplace, browser, result
                )
                if phase_result is not None:
                    all_snapshots.extend(phase_result)
                    total_discovered += len(phase_result)

        result["products_discovered"] = total_discovered
        result["products_scraped"] = len(all_snapshots)
        return all_snapshots

    def _run_discovery(
        self,
        marketplace: Marketplace,
        browser: Any,
        result: dict[str, Any],
    ) -> list[ProductSnapshot] | None:
        """Run discovery + scraping for a single marketplace.

        Args:
            marketplace: Target marketplace enum.
            browser: BrowserManager context.
            result: Mutable result dict.

        Returns:
            List of snapshots, or ``None`` on failure.
        """
        phase_start = time.monotonic()
        phase_name = f"discovery_scraping_{marketplace.value.lower()}"

        try:
            # Discovery
            engine = MarketplaceFactory.create_discovery_engine(
                marketplace, browser.page, self._settings
            )
            products = engine.discover()
            unique = ProductFileHandler.deduplicate_products(products)
            csv_path, json_path = self._get_catalog_paths(marketplace)
            ProductFileHandler.save_products(unique, csv_path, json_path)
            logger.info(
                "{}: discovered {} products", marketplace.value, len(unique)
            )

            # Scraping
            scraper = MarketplaceFactory.create_scraper(
                marketplace, browser.page, self._settings
            )
            snapshots = scraper.scrape(unique)
            snap_csv, snap_json = self._get_snapshot_paths(marketplace)
            SnapshotExporter.save_snapshots(snapshots, snap_csv, snap_json)
            logger.info(
                "{}: scraped {} snapshots", marketplace.value, len(snapshots)
            )

            duration = round(time.monotonic() - phase_start, 2)
            self._phases.append({
                "name": phase_name,
                "status": "success",
                "duration_seconds": duration,
                "products": len(unique),
                "snapshots": len(snapshots),
            })
            return snapshots

        except Exception as exc:
            duration = round(time.monotonic() - phase_start, 2)
            error_msg = f"{phase_name}: {type(exc).__name__}: {exc}"
            result["errors"].append(error_msg)
            self._phases.append({
                "name": phase_name,
                "status": "failure",
                "duration_seconds": duration,
                "error": str(exc),
            })
            logger.error("{} failed: {}", phase_name, exc)
            return None

    def _load_existing_snapshots(
        self, result: dict[str, Any]
    ) -> list[ProductSnapshot]:
        """Load snapshots from pre-existing CSV files.

        Used when ``skip_browser=True`` and data was generated
        by a prior run.

        Args:
            result: Mutable result dict.

        Returns:
            Combined list of snapshots from all marketplaces.
        """
        import pandas as pd

        all_snapshots: list[ProductSnapshot] = []
        supported = MarketplaceFactory.supported_marketplaces()

        for marketplace in supported:
            try:
                csv_path, _ = self._get_snapshot_paths(marketplace)
            except ValueError:
                logger.debug("No snapshot paths configured for {}", marketplace.value)
                continue

            if not csv_path.exists():
                logger.warning("No snapshot CSV for {}: {}", marketplace.value, csv_path)
                continue

            try:
                df = pd.read_csv(csv_path, encoding="utf-8")
                for _, row in df.iterrows():
                    all_snapshots.append(
                        ProductSnapshot(
                            marketplace=row.get("marketplace", marketplace.value),
                            product_id=str(row.get("asin", row.get("product_id", ""))),
                            product_name=str(row.get("product_name", "")),
                            product_url=str(row.get("product_url", "")),
                            selling_price=float(row["selling_price"]) if pd.notna(row.get("selling_price")) else 0.0,
                            mrp=float(row["mrp"]) if pd.notna(row.get("mrp")) else None,
                            discount_percent=float(row["discount_percent"]) if pd.notna(row.get("discount_percent")) else None,
                            stock_status=row.get("stock_status", "UNKNOWN"),
                            currency=row.get("currency", "INR"),
                        )
                    )
                logger.info(
                    "Loaded {} snapshots from {}", len(df), csv_path.name
                )
            except Exception as exc:
                logger.warning("Failed to load {}: {}", csv_path, exc)

        result["products_scraped"] = len(all_snapshots)
        return all_snapshots

    # ------------------------------------------------------------------
    # Phase 3: Normalization
    # ------------------------------------------------------------------

    def _run_normalization(
        self,
        snapshots: list[ProductSnapshot],
        result: dict[str, Any],
    ) -> list[NormalizedProduct]:
        """Run normalization on scraped snapshots.

        Automatically uses Claude AI when an API key is configured,
        falls back to rule-based normalization otherwise.

        Args:
            snapshots: ProductSnapshot records from scraping.
            result: Mutable result dict.

        Returns:
            List of NormalizedProduct records.
        """
        phase_start = time.monotonic()
        phase_name = "normalization"

        try:
            claude_client = None
            if self._settings.anthropic_api_key:
                from src.ai.claude_client import ClaudeClient

                claude_client = ClaudeClient(
                    api_key=self._settings.anthropic_api_key,
                    model=self._settings.claude_model,
                    max_tokens=self._settings.claude_max_tokens,
                    timeout=self._settings.claude_timeout_seconds,
                    max_retries=self._settings.claude_max_retries,
                )

            pipeline = NormalizationPipeline(
                claude_client=claude_client,
                batch_size=self._settings.normalization_batch_size,
            )
            normalized = pipeline.run(
                snapshots,
                brand=self._settings.brand_name,
                csv_path=self._settings.normalized_csv_path,
                json_path=self._settings.normalized_json_path,
            )

            result["normalized_products"] = len(normalized)
            duration = round(time.monotonic() - phase_start, 2)
            self._phases.append({
                "name": phase_name,
                "status": "success",
                "duration_seconds": duration,
                "products": len(normalized),
            })
            logger.info("Normalization complete: {} products", len(normalized))
            return normalized

        except Exception as exc:
            if claude_client is not None:
                logger.warning(
                    "Claude normalization failed ({}), falling back to rule-based.",
                    exc,
                )
                try:
                    from src.ai.rule_based_normalizer import RuleBasedNormalizer

                    normalizer = RuleBasedNormalizer(self._settings.brand_name)
                    normalized = normalizer.normalize(snapshots)

                    if self._settings.normalized_csv_path and self._settings.normalized_json_path:
                        from src.services.normalized_exporter import NormalizedExporter
                        NormalizedExporter.save_normalized(
                            normalized,
                            self._settings.normalized_csv_path,
                            self._settings.normalized_json_path,
                        )

                    result["normalized_products"] = len(normalized)
                    duration = round(time.monotonic() - phase_start, 2)
                    self._phases.append({
                        "name": phase_name,
                        "status": "success",
                        "duration_seconds": duration,
                        "products": len(normalized),
                        "mode": "rule_based_fallback",
                    })
                    logger.info(
                        "Rule-based fallback complete: {} products", len(normalized)
                    )
                    return normalized
                except Exception as fallback_exc:
                    logger.error("Rule-based fallback also failed: {}", fallback_exc)

            duration = round(time.monotonic() - phase_start, 2)
            error_msg = f"{phase_name}: {type(exc).__name__}: {exc}"
            result["errors"].append(error_msg)
            self._phases.append({
                "name": phase_name,
                "status": "failure",
                "duration_seconds": duration,
                "error": str(exc),
            })
            logger.error("{} failed: {}", phase_name, exc)
            return []

    # ------------------------------------------------------------------
    # Phase 4: Comparison
    # ------------------------------------------------------------------

    def _run_comparison(
        self,
        normalized: list[NormalizedProduct],
        result: dict[str, Any],
    ) -> tuple[PipelineRun, list[ChangeEvent]]:
        """Run historical comparison and detect changes.

        Args:
            normalized: NormalizedProduct records.
            result: Mutable result dict.

        Returns:
            Tuple of (current PipelineRun, list of ChangeEvents).
        """
        phase_start = time.monotonic()
        phase_name = "comparison"

        try:
            pipeline = ComparisonPipeline(
                db_path=self._settings.database_path,
            )
            events = pipeline.run(normalized)

            # Load the pipeline run from DB
            from src.storage.sqlite_client import SQLiteClient
            from src.storage.repositories.pipeline_run_repository import (
                PipelineRunRepository,
            )

            with SQLiteClient(self._settings.database_path) as client:
                run_repo = PipelineRunRepository(client)
                current_run = run_repo.get_latest_completed()

            if current_run is None:
                current_run = PipelineRun(
                    status=RunStatus.COMPLETED,
                    normalized_products=len(normalized),
                    change_events_generated=len(events),
                )

            result["change_events"] = len(events)
            duration = round(time.monotonic() - phase_start, 2)
            self._phases.append({
                "name": phase_name,
                "status": "success",
                "duration_seconds": duration,
                "events": len(events),
                "run_id": current_run.id,
            })
            logger.info("Comparison complete: {} events", len(events))
            return current_run, events

        except Exception as exc:
            duration = round(time.monotonic() - phase_start, 2)
            error_msg = f"{phase_name}: {type(exc).__name__}: {exc}"
            result["errors"].append(error_msg)
            self._phases.append({
                "name": phase_name,
                "status": "failure",
                "duration_seconds": duration,
                "error": str(exc),
            })
            logger.error("{} failed: {}", phase_name, exc)
            empty_run = PipelineRun(status=RunStatus.COMPLETED)
            return empty_run, []

    # ------------------------------------------------------------------
    # Phase 5: Google Sheets
    # ------------------------------------------------------------------

    def _run_sheets(
        self,
        current_run: PipelineRun,
        events: list[ChangeEvent],
        result: dict[str, Any],
    ) -> str | None:
        """Export to Google Sheets dashboard.

        Args:
            current_run: Current pipeline run.
            events: Detected change events.
            result: Mutable result dict.

        Returns:
            Dashboard URL if successful, else ``None``.
        """
        if self._skip_sheets:
            logger.info("Sheets phase skipped.")
            return None

        phase_start = time.monotonic()
        phase_name = "google_sheets"

        credentials_path = (
            self._settings.data_dir.parent
            / self._settings.google_credentials_filename
        )
        if not credentials_path.exists():
            logger.info("Google credentials not found — skipping Sheets phase.")
            self._phases.append({
                "name": phase_name,
                "status": "skipped",
                "duration_seconds": 0,
                "reason": "credentials not found",
            })
            return None

        try:
            pipeline = SheetsPipeline(
                db_path=self._settings.database_path,
                credentials_path=credentials_path,
                spreadsheet_title=self._settings.google_spreadsheet_title,
                spreadsheet_url=self._settings.google_spreadsheet_url,
                folder_id=self._settings.google_drive_folder_id,
            )
            url = pipeline.run()

            result["google_sheet_updated"] = True
            duration = round(time.monotonic() - phase_start, 2)
            self._phases.append({
                "name": phase_name,
                "status": "success",
                "duration_seconds": duration,
                "url": url,
            })
            logger.info("Sheets updated: {}", url)
            return url

        except Exception as exc:
            duration = round(time.monotonic() - phase_start, 2)
            error_msg = f"{phase_name}: {type(exc).__name__}: {exc}"
            result["errors"].append(error_msg)
            self._phases.append({
                "name": phase_name,
                "status": "failure",
                "duration_seconds": duration,
                "error": str(exc),
            })
            logger.error("{} failed: {}", phase_name, exc)
            return None

    # ------------------------------------------------------------------
    # Phase 6: Email
    # ------------------------------------------------------------------

    def _run_email(
        self,
        current_run: PipelineRun,
        events: list[ChangeEvent],
        dashboard_url: str | None,
        result: dict[str, Any],
    ) -> None:
        """Send email notification digest.

        Args:
            current_run: Current pipeline run.
            events: Detected change events.
            dashboard_url: Optional Google Sheets URL.
            result: Mutable result dict.
        """
        if self._skip_email:
            logger.info("Email phase skipped.")
            return

        phase_start = time.monotonic()
        phase_name = "email"

        if not self._settings.email_enabled:
            logger.info("Email disabled in settings — skipping.")
            self._phases.append({
                "name": phase_name,
                "status": "skipped",
                "duration_seconds": 0,
                "reason": "email disabled",
            })
            return

        try:
            from src.email.email_sender import SmtpConfig

            smtp_config = SmtpConfig(
                host=self._settings.smtp_host,
                port=self._settings.smtp_port,
                username=self._settings.smtp_username,
                password=self._settings.smtp_password,
                from_email=self._settings.email_from,
            )

            pipeline = EmailPipeline(
                brand_name=self._settings.brand_name,
                app_version="1.0.0",
                output_dir=self._settings.data_dir.parent / "outputs",
                smtp_config=smtp_config,
                email_to=self._settings.email_to,
                email_enabled=self._settings.email_enabled,
            )
            email_result = pipeline.run(
                current_run=current_run,
                events=events,
                dashboard_url=dashboard_url,
            )

            sent = email_result is not None and email_result.success
            result["email_sent"] = sent
            duration = round(time.monotonic() - phase_start, 2)
            self._phases.append({
                "name": phase_name,
                "status": "success" if sent else "skipped",
                "duration_seconds": duration,
            })
            if sent:
                logger.info("Email sent successfully.")
            else:
                logger.info("Email not sent (no events or send skipped).")

        except Exception as exc:
            duration = round(time.monotonic() - phase_start, 2)
            error_msg = f"{phase_name}: {type(exc).__name__}: {exc}"
            result["errors"].append(error_msg)
            self._phases.append({
                "name": phase_name,
                "status": "failure",
                "duration_seconds": duration,
                "error": str(exc),
            })
            logger.error("{} failed: {}", phase_name, exc)

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------

    def _get_catalog_paths(
        self, marketplace: Marketplace
    ) -> tuple[Path, Path]:
        """Return (csv_path, json_path) for discovery catalog."""
        if marketplace == Marketplace.AMAZON:
            return self._settings.amazon_csv_path, self._settings.amazon_json_path
        if marketplace == Marketplace.FLIPKART:
            return self._settings.flipkart_csv_path, self._settings.flipkart_json_path
        if marketplace == Marketplace.NYKAA:
            return self._settings.nykaa_csv_path, self._settings.nykaa_json_path
        if marketplace == Marketplace.MYNTRA:
            return self._settings.myntra_csv_path, self._settings.myntra_json_path
        raise ValueError(f"No catalog paths for {marketplace.value}")

    def _get_snapshot_paths(
        self, marketplace: Marketplace
    ) -> tuple[Path, Path]:
        """Return (csv_path, json_path) for snapshot output."""
        if marketplace == Marketplace.AMAZON:
            return (
                self._settings.amazon_snapshots_csv_path,
                self._settings.amazon_snapshots_json_path,
            )
        if marketplace == Marketplace.FLIPKART:
            return (
                self._settings.flipkart_snapshots_csv_path,
                self._settings.flipkart_snapshots_json_path,
            )
        if marketplace == Marketplace.NYKAA:
            return (
                self._settings.nykaa_snapshots_csv_path,
                self._settings.nykaa_snapshots_json_path,
            )
        if marketplace == Marketplace.MYNTRA:
            return (
                self._settings.myntra_snapshots_csv_path,
                self._settings.myntra_snapshots_json_path,
            )
        raise ValueError(f"No snapshot paths for {marketplace.value}")
