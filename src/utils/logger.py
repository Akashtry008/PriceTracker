"""Centralized Loguru logging configuration.

Supports two output modes:

- **Console** (default): Colored, human-readable text format.
- **JSON**: Structured JSON for production, n8n, Docker, CI.

JSON log fields::

    {
        "timestamp": "2025-01-15T10:30:00Z",
        "level": "INFO",
        "pipeline": "Normalization",
        "marketplace": "Amazon",
        "run_id": "abc-123",
        "duration_ms": 1542,
        "message": "Scraping completed",
        "module": "src.scrapers.amazon_scraper",
        "function": "scrape",
        "line": 42
    }

Secret masking is integrated via ``SecretMasker``.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

from config.settings import Settings


class _JSONFormatter:
    """Formats log records as structured JSON."""

    def __init__(self) -> None:
        from src.utils.secret_masker import SecretMasker

        self._masker = SecretMasker()

    def __call__(self, record: dict[str, Any]) -> str:
        """Format a log record as a JSON line."""
        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record["level"].name,
            "message": self._masker.mask(record["message"]),
            "module": record["module"],
            "function": record["function"],
            "line": record["line"],
        }

        # Extract structured fields from extra
        extra = record.get("extra", {})
        for field in ("pipeline", "marketplace", "run_id", "duration_ms", "phase"):
            if field in extra and extra[field] is not None:
                log_entry[field] = extra[field]

        # Add exception info if present
        if record["exception"]:
            log_entry["exception"] = {
                "type": record["exception"].type.__name__,
                "value": str(record["exception"].value),
                "traceback": bool(record["exception"].traceback),
            }

        return json.dumps(log_entry, default=str, ensure_ascii=False)


def _json_formatter(record: dict[str, Any]) -> str:
    """Loguru format function that produces JSON lines."""
    formatter = _JSONFormatter()
    return formatter(record)


def setup_logger(
    settings: Settings,
    json_mode: bool = False,
) -> None:
    """Configure Loguru sinks for console and rotating file output.

    Args:
        settings: Application settings containing log paths and level.
        json_mode: If True, use structured JSON format for log files.
    """
    logger.remove()

    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = settings.logs_dir / "discovery.log"
    pipeline_log_file = settings.logs_dir / "full_pipeline.log"

    # Console sink — colored text (always)
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
            "<level>{message}</level>"
        ),
        colorize=True,
    )

    # File sink — JSON or text
    if json_mode:
        logger.add(
            log_file,
            level=settings.log_level.upper(),
            format=_json_formatter,
            rotation="10 MB",
            retention="14 days",
            encoding="utf-8",
        )
        logger.add(
            pipeline_log_file,
            level=settings.log_level.upper(),
            format=_json_formatter,
            rotation="10 MB",
            retention="30 days",
            encoding="utf-8",
            filter=lambda record: "pipeline" in record.get("extra", {}),
        )
    else:
        logger.add(
            log_file,
            level=settings.log_level.upper(),
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function} - {message}",
            rotation="10 MB",
            retention="14 days",
            encoding="utf-8",
        )

    logger.debug("Logger initialized. Log file: {}", log_file)


def get_logger():
    """Return the configured Loguru logger instance."""
    return logger
