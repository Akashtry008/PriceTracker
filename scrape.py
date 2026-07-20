"""Price Tracker -- Phase 2 Amazon product scraper entry point.

Reads the discovery catalog produced by Phase 1, visits each product page,
and extracts price, MRP, discount, and stock data. Outputs snapshot files
to ``data/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path when running as `python scrape.py`
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from config.settings import get_settings
from src.models.product import Product
from src.scrapers.amazon_scraper import AmazonScraper
from src.services.snapshot_exporter import SnapshotExporter
from src.utils.browser import BrowserManager
from src.utils.logger import get_logger, setup_logger


def _load_catalog(csv_path: Path) -> list[Product]:
    """Load the discovery catalog from a Phase 1 CSV file.

    Args:
        csv_path: Path to ``amazon_products.csv``.

    Returns:
        List of ``Product`` records parsed from the CSV.

    Raises:
        FileNotFoundError: If the CSV file does not exist.
        ValueError: If the CSV is empty or missing required columns.
    """
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Catalog not found: {csv_path}. Run 'python main.py' first."
        )

    dataframe = pd.read_csv(csv_path, encoding="utf-8")

    if dataframe.empty:
        raise ValueError(f"Catalog is empty: {csv_path}")

    products: list[Product] = []
    for _, row in dataframe.iterrows():
        products.append(
            Product(
                marketplace=row["marketplace"],
                product_id=row["asin"],
                name=row["product_name"],
                url=row["product_url"],
                image_url=row.get("image_url"),
            )
        )

    return products


def main() -> int:
    """Run Amazon India price and stock scraper.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    settings = get_settings()
    setup_logger(settings)
    logger = get_logger()

    logger.info("=== Phase 2: Amazon Price & Stock Scraper ===")
    logger.info("Brand: {} | Headless: {}", settings.brand_name, settings.headless)

    try:
        logger.info("Loading catalog from {}...", settings.amazon_csv_path)
        products = _load_catalog(settings.amazon_csv_path)
        logger.info("{} products loaded.", len(products))

        with BrowserManager(settings) as browser:
            scraper = AmazonScraper(browser.page, settings)
            snapshots = scraper.scrape(products)

        SnapshotExporter.save_snapshots(
            snapshots,
            settings.amazon_snapshots_csv_path,
            settings.amazon_snapshots_json_path,
        )

        logger.info(
            "Phase 2 complete. {} snapshots saved.",
            len(snapshots),
        )
        return 0

    except KeyboardInterrupt:
        logger.warning("Scraping interrupted by user.")
        return 130

    except Exception as exc:
        logger.exception("Scraping failed: {}", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
