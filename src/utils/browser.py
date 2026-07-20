"""Reusable Playwright browser lifecycle manager."""

from __future__ import annotations

import signal
from types import TracebackType
from typing import TYPE_CHECKING

from loguru import logger
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from config.settings import Settings

if TYPE_CHECKING:
    pass


class BrowserManager:
    """Context manager that owns Playwright browser, context, and page lifecycle.

    Handles graceful shutdown on SIGINT/SIGTERM and ensures resources are
    released even when navigation fails mid-crawl.
    """

    def __init__(self, settings: Settings) -> None:
        """Initialize the manager with application settings.

        Args:
            settings: Configuration for headless mode, timeouts, and user agent.
        """
        self._settings = settings
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._original_sigint = None
        self._original_sigterm = None

    @property
    def page(self) -> Page:
        """Return the active Playwright page."""
        if self._page is None:
            raise RuntimeError("BrowserManager is not started. Use as context manager.")
        return self._page

    def __enter__(self) -> BrowserManager:
        """Start Playwright and open a configured browser context."""
        self._install_signal_handlers()
        self._playwright = sync_playwright().start()
        browser_type = getattr(self._playwright, self._settings.browser_type, None)
        if browser_type is None:
            raise ValueError(f"Unsupported browser type: {self._settings.browser_type}")
        self._browser = browser_type.launch(
            headless=self._settings.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-http2",
                "--disable-features=IsolateOrigins,site-per-process",
            ] if self._settings.browser_type == "chromium" else [],
        )
        self._context = self._browser.new_context(
            user_agent=self._settings.user_agent,
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1366, "height": 768},
            geolocation={"latitude": 28.6139, "longitude": 77.2090},
            permissions=["geolocation"],
            extra_http_headers={
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;q=0.9,"
                    "image/avif,image/webp,*/*;q=0.8"
                ),
                "Accept-Language": "en-IN,en;q=0.9",
                "Upgrade-Insecure-Requests": "1",
            },
        )
        self._context.set_default_timeout(self._settings.timeout_ms)
        self._context.set_default_navigation_timeout(
            self._settings.navigation_timeout_ms
        )
        self._page = self._context.new_page()
        logger.debug(
            "Browser started (headless={}, timeout={}ms)",
            self._settings.headless,
            self._settings.timeout_ms,
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close browser resources and restore signal handlers."""
        self._restore_signal_handlers()
        self._shutdown()

    def _shutdown(self) -> None:
        """Release Playwright resources in reverse creation order."""
        for resource_name, resource in (
            ("page", self._page),
            ("context", self._context),
            ("browser", self._browser),
            ("playwright", self._playwright),
        ):
            if resource is None:
                continue
            try:
                if resource_name == "playwright":
                    resource.stop()
                else:
                    resource.close()
            except Exception as exc:  # noqa: BLE001 — best-effort cleanup
                logger.warning("Error closing {}: {}", resource_name, exc)

        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None
        logger.debug("Browser shut down cleanly")

    def _install_signal_handlers(self) -> None:
        """Register handlers for graceful shutdown on interrupt signals."""
        def _handle_signal(signum: int, _frame: object | None) -> None:
            logger.warning("Received signal {}. Shutting down browser...", signum)
            self._shutdown()
            raise SystemExit(128 + signum)

        try:
            self._original_sigint = signal.signal(signal.SIGINT, _handle_signal)
            self._original_sigterm = signal.signal(signal.SIGTERM, _handle_signal)
        except (ValueError, OSError):
            # Signal handlers cannot be set on non-main threads (e.g. some test runners).
            logger.debug("Signal handlers not installed on this platform/thread")

    def _restore_signal_handlers(self) -> None:
        """Restore original signal handlers after browser session ends."""
        try:
            if self._original_sigint is not None:
                signal.signal(signal.SIGINT, self._original_sigint)
            if self._original_sigterm is not None:
                signal.signal(signal.SIGTERM, self._original_sigterm)
        except (ValueError, OSError):
            pass
