"""Shared Playwright navigation with retry logic.

Extracted from ``AmazonDiscoveryEngine`` and ``AmazonScraper`` to
eliminate duplication. Both discovery engines and scrapers need
the same tenacity-backed navigation retry — this module provides
it as a reusable function.
"""

from __future__ import annotations

from typing import Literal

from loguru import logger
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config.settings import Settings

WaitUntil = Literal["commit", "domcontentloaded", "load", "networkidle"]


def navigate_with_retry(
    page: Page,
    url: str,
    settings: Settings,
    *,
    wait_until: WaitUntil = "load",
) -> None:
    """Navigate to a URL with tenacity-backed retries on transient failures.

    Retries ``PlaywrightTimeoutError``, ``PlaywrightError``, and ``OSError``.
    Does NOT retry parsing errors or business logic failures.

    Args:
        page: Active Playwright ``Page`` instance.
        url: Target URL to navigate to.
        settings: Application configuration for retry counts and backoff.
        wait_until: Playwright navigation wait strategy.
            ``"load"`` waits for all resources (default).
            ``"domcontentloaded"`` waits for DOM ready only — use for
            sites that cause HTTP/2 protocol errors with full load wait
            (e.g. Nykaa, Myntra).

    Raises:
        The last exception after all retry attempts are exhausted.
    """
    attempts = settings.retry_attempts
    wait = wait_exponential(
        multiplier=settings.retry_wait_seconds,
        min=settings.retry_wait_seconds,
        max=30,
    )

    @retry(
        stop=stop_after_attempt(attempts),
        wait=wait,
        retry=retry_if_exception_type(
            (PlaywrightTimeoutError, PlaywrightError, OSError)
        ),
        reraise=True,
    )
    def _navigate() -> None:
        page.goto(url, wait_until=wait_until)

    try:
        _navigate()
    except Exception as exc:
        logger.error("Navigation failed after {} attempts: {}", attempts, exc)
        raise
