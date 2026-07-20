"""Unified marketplace discovery and scraping entry point.

Usage:
    python run_marketplace.py --marketplace amazon --phase discover
    python run_marketplace.py --marketplace amazon --phase scrape
    python run_marketplace.py --marketplace amazon --phase all
    python run_marketplace.py --marketplace flipkart --phase all
    python run_marketplace.py --list
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from config.settings import get_settings
from src.marketplace.marketplace_enum import Marketplace
from src.marketplace.marketplace_factory import MarketplaceFactory
from src.models.product import Product
from src.services.snapshot_exporter import SnapshotExporter
from src.utils.browser import BrowserManager
from src.utils.file_handler import ProductFileHandler
from src.utils.logger import get_logger, setup_logger


# ------------------------------------------------------------------
# Catalog I/O
# ------------------------------------------------------------------

def _load_catalog(csv_path: Path) -> list[Product]:
    """Load a discovery catalog from a CSV file.

    Args:
        csv_path: Path to the marketplace products CSV.

    Returns:
        List of ``Product`` records.

    Raises:
        FileNotFoundError: If the CSV does not exist.
        ValueError: If the CSV is empty.
    """
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Catalog not found: {csv_path}. Run discovery first."
        )

    dataframe = pd.read_csv(csv_path, encoding="utf-8")
    if dataframe.empty:
        raise ValueError(f"Catalog is empty: {csv_path}")

    products: list[Product] = []
    for _, row in dataframe.iterrows():
        products.append(
            Product(
                marketplace=row["marketplace"],
                product_id=str(row["asin"]),
                name=row["product_name"],
                url=row["product_url"],
                image_url=row.get("image_url") if pd.notna(row.get("image_url")) else None,
            )
        )

    return products


# ------------------------------------------------------------------
# Path resolution
# ------------------------------------------------------------------

def _get_catalog_path(marketplace: Marketplace) -> Path:
    """Return the catalog CSV path for the given marketplace."""
    settings = get_settings()
    _catalog_map = {
        Marketplace.AMAZON: settings.amazon_csv_path,
        Marketplace.FLIPKART: settings.flipkart_csv_path,
        Marketplace.NYKAA: settings.nykaa_csv_path,
        Marketplace.MYNTRA: settings.myntra_csv_path,
    }
    path = _catalog_map.get(marketplace)
    if path is None:
        raise ValueError(f"No catalog path defined for {marketplace.value}")
    return path


def _get_snapshot_paths(marketplace: Marketplace) -> tuple[Path, Path]:
    """Return (csv_path, json_path) for snapshot output."""
    settings = get_settings()
    _snap_map = {
        Marketplace.AMAZON: (settings.amazon_snapshots_csv_path, settings.amazon_snapshots_json_path),
        Marketplace.FLIPKART: (settings.flipkart_snapshots_csv_path, settings.flipkart_snapshots_json_path),
        Marketplace.NYKAA: (settings.nykaa_snapshots_csv_path, settings.nykaa_snapshots_json_path),
        Marketplace.MYNTRA: (settings.myntra_snapshots_csv_path, settings.myntra_snapshots_json_path),
    }
    paths = _snap_map.get(marketplace)
    if paths is None:
        raise ValueError(f"No snapshot paths defined for {marketplace.value}")
    return paths


# ------------------------------------------------------------------
# Pipeline stages
# ------------------------------------------------------------------

def _run_discover(marketplace: Marketplace) -> int:
    """Run product discovery for the given marketplace."""
    settings = get_settings()
    logger = get_logger()

    logger.info("=== Discovery: {} ===", marketplace.value)
    logger.info("Brand: {} | Max pages: {}", settings.brand_name, settings.max_pages)

    try:
        with BrowserManager(settings) as browser:
            engine = MarketplaceFactory.create_discovery_engine(
                marketplace, browser.page, settings
            )
            products = engine.discover()

        unique_products = ProductFileHandler.deduplicate_products(products)

        _discover_paths = {
            Marketplace.AMAZON: (settings.amazon_csv_path, settings.amazon_json_path),
            Marketplace.FLIPKART: (settings.flipkart_csv_path, settings.flipkart_json_path),
            Marketplace.NYKAA: (settings.nykaa_csv_path, settings.nykaa_json_path),
            Marketplace.MYNTRA: (settings.myntra_csv_path, settings.myntra_json_path),
        }
        csv_path, json_path = _discover_paths[marketplace]

        ProductFileHandler.save_products(unique_products, csv_path, json_path)
        logger.info(
            "Discovery complete. {} unique products saved.", len(unique_products)
        )
        return 0

    except KeyboardInterrupt:
        logger.warning("Discovery interrupted by user.")
        return 130
    except Exception as exc:
        logger.exception("Discovery failed: {}", exc)
        return 1


def _run_scrape(marketplace: Marketplace) -> int:
    """Run price/stock scraping for the given marketplace."""
    settings = get_settings()
    logger = get_logger()

    logger.info("=== Scraping: {} ===", marketplace.value)
    logger.info("Brand: {} | Headless: {}", settings.brand_name, settings.headless)

    try:
        catalog_path = _get_catalog_path(marketplace)
        logger.info("Loading catalog from {}...", catalog_path)
        products = _load_catalog(catalog_path)
        logger.info("{} products loaded.", len(products))

        with BrowserManager(settings) as browser:
            scraper = MarketplaceFactory.create_scraper(
                marketplace, browser.page, settings
            )
            snapshots = scraper.scrape(products)

        csv_path, json_path = _get_snapshot_paths(marketplace)
        SnapshotExporter.save_snapshots(snapshots, csv_path, json_path)
        logger.info("Phase complete. {} snapshots saved.", len(snapshots))
        return 0

    except KeyboardInterrupt:
        logger.warning("Scraping interrupted by user.")
        return 130
    except Exception as exc:
        logger.exception("Scraping failed: {}", exc)
        return 1


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Price Tracker — Multi-Marketplace Discovery & Scraper",
    )
    parser.add_argument(
        "--marketplace",
        type=str,
        choices=[m.value.lower() for m in Marketplace],
        help="Target marketplace (amazon, flipkart, ...)",
    )
    parser.add_argument(
        "--phase",
        type=str,
        choices=["discover", "scrape", "all"],
        default="all",
        help="Pipeline phase to run (default: all)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all supported marketplaces and exit",
    )
    return parser.parse_args()


def main() -> int:
    """Run the marketplace pipeline.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    args = _parse_args()

    settings = get_settings()
    setup_logger(settings)

    if args.list:
        supported = MarketplaceFactory.supported_marketplaces()
        print("Supported marketplaces:")
        for mp in supported:
            print(f"  - {mp.value.lower()}")
        return 0

    if not args.marketplace:
        print("Error: --marketplace is required. Use --list to see options.")
        return 1

    marketplace_map = {m.value.lower(): m for m in Marketplace}
    marketplace = marketplace_map.get(args.marketplace.lower())
    if marketplace is None:
        print(f"Error: Unknown marketplace '{args.marketplace}'. Use --list to see options.")
        return 1

    if args.phase in ("discover", "all"):
        exit_code = _run_discover(marketplace)
        if exit_code != 0:
            return exit_code

    if args.phase in ("scrape", "all"):
        exit_code = _run_scrape(marketplace)
        if exit_code != 0:
            return exit_code

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
