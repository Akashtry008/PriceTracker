"""Unified CLI entry point for the full PriceTracker pipeline.

Executes all six phases and outputs structured JSON to stdout.
Designed for n8n orchestration, cron scheduling, and manual runs.

Usage:
    python run_pipeline.py
    python run_pipeline.py --skip-browser
    python run_pipeline.py --skip-browser --skip-sheets --skip-email
    python run_pipeline.py --json-only

Exit codes:
    0 — Pipeline completed (success or partial success).
    1 — Pipeline failed with unrecoverable error.

stdout: JSON result (consumed by n8n).
stderr: Log messages (controlled by LOG_LEVEL env var).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path when running as `python run_pipeline.py`
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import get_settings
from src.pipeline.full_pipeline import FullPipeline
from src.utils.logger import setup_logger


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="PriceTracker — Full Pipeline Runner",
    )
    parser.add_argument(
        "--skip-browser",
        action="store_true",
        default=False,
        help="Skip Discovery and Scraping phases (requires existing data files).",
    )
    parser.add_argument(
        "--skip-sheets",
        action="store_true",
        default=False,
        help="Skip Google Sheets export phase.",
    )
    parser.add_argument(
        "--skip-email",
        action="store_true",
        default=False,
        help="Skip Email notification phase.",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        default=False,
        help="Output only JSON to stdout (suppress log formatting).",
    )
    return parser.parse_args()


def main() -> int:
    """Execute the full pipeline.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    args = _parse_args()
    settings = get_settings()

    # When --json-only, redirect loguru to stderr only
    if args.json_only:
        settings.log_level = "WARNING"

    setup_logger(settings)

    pipeline = FullPipeline(
        settings=settings,
        skip_browser=args.skip_browser,
        skip_sheets=args.skip_sheets,
        skip_email=args.skip_email,
    )

    result = pipeline.run()
    json_output = pipeline.to_json(result)

    # Always write JSON to stdout (n8n reads this)
    print(json_output)

    # Exit code: 0 for success, 1 for failure
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
