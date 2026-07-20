"""Price Tracker — Phase 1 Amazon product discovery entry point."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path when running as `python main.py`
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings
from src.discovery.amazon_discovery import AmazonDiscoveryEngine
from src.utils.browser import BrowserManager
from src.utils.file_handler import ProductFileHandler
from src.utils.logger import get_logger, setup_logger


def main() -> int:
    """Run Amazon India product discovery and persist the catalog.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    settings = get_settings()
    setup_logger(settings)
    logger = get_logger()

    logger.info("=== Phase 1: Amazon Product Discovery ===")
    logger.info("Brand: {} | Max pages: {} | Headless: {}", settings.brand_name, settings.max_pages, settings.headless)

    try:
        with BrowserManager(settings) as browser:
            engine = AmazonDiscoveryEngine(browser.page, settings)
            products = engine.discover()

        unique_products = ProductFileHandler.deduplicate_products(products)
        ProductFileHandler.save_products(
            unique_products,
            settings.amazon_csv_path,
            settings.amazon_json_path,
        )

        logger.info("Discovery complete. {} unique products saved.", len(unique_products))
        return 0

    except KeyboardInterrupt:
        logger.warning("Discovery interrupted by user.")
        return 130

    except Exception as exc:
        logger.exception("Discovery failed: {}", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
