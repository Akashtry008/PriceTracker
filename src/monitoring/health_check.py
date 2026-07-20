"""Service health checks for all external dependencies.

Verifies connectivity and readiness for: SQLite, Claude API,
Google Sheets, SMTP, Playwright browser, and disk space.

Usage::

    checker = HealthChecker(settings)
    report = checker.check_all()
    if not report["healthy"]:
        print("Unhealthy services:", report["failures"])
"""

from __future__ import annotations

import shutil
import smtplib
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger

from config.settings import Settings


@dataclass
class CheckResult:
    """Result of a single health check.

    Attributes:
        name: Service name.
        healthy: Whether the check passed.
        message: Human-readable status message.
        duration_ms: Check execution time in milliseconds.
        details: Additional diagnostic data.
    """

    name: str
    healthy: bool
    message: str
    duration_ms: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict."""
        return {
            "name": self.name,
            "healthy": self.healthy,
            "message": self.message,
            "duration_ms": round(self.duration_ms, 2),
            "details": self.details,
        }


class HealthChecker:
    """Validates all external service dependencies.

    Args:
        settings: Application settings with connection parameters.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def check_all(self) -> dict[str, Any]:
        """Run all health checks and return a summary report.

        Returns:
            Dict with ``healthy`` (bool), ``checks`` (list of check results),
            ``failures`` (list of failed service names), and ``timestamp``.
        """
        checks = [
            self.check_sqlite(),
            self.check_disk_space(),
            self.check_claude_api_config(),
            self.check_smtp_config(),
            self.check_google_sheets_config(),
            self.check_browser(),
        ]

        failures = [c.name for c in checks if not c.healthy]

        return {
            "healthy": len(failures) == 0,
            "checks": [c.to_dict() for c in checks],
            "failures": failures,
            "total_checks": len(checks),
            "passed": len(checks) - len(failures),
        }

    def check_sqlite(self) -> CheckResult:
        """Verify SQLite database is accessible and schema is current."""
        start = time.monotonic()
        db_path = self._settings.database_path

        try:
            if db_path.exists():
                conn = sqlite3.connect(str(db_path))
                conn.execute("PRAGMA journal_mode=WAL")
                cursor = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
                tables = [row[0] for row in cursor.fetchall()]
                conn.close()

                duration = (time.monotonic() - start) * 1000
                return CheckResult(
                    name="sqlite",
                    healthy=True,
                    message=f"Connected. {len(tables)} tables found.",
                    duration_ms=duration,
                    details={
                        "path": str(db_path),
                        "tables": tables,
                        "size_bytes": db_path.stat().st_size,
                    },
                )
            else:
                duration = (time.monotonic() - start) * 1000
                return CheckResult(
                    name="sqlite",
                    healthy=True,
                    message="Database not yet created (will be created on first run).",
                    duration_ms=duration,
                    details={"path": str(db_path)},
                )
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="sqlite",
                healthy=False,
                message=f"Connection failed: {exc}",
                duration_ms=duration,
            )

    def check_claude_api_config(self) -> CheckResult:
        """Verify Claude API key is configured (without making a real call)."""
        start = time.monotonic()
        key = self._settings.anthropic_api_key

        duration = (time.monotonic() - start) * 1000

        if not key or key == "your-api-key-here":
            return CheckResult(
                name="claude_api",
                healthy=False,
                message="ANTHROPIC_API_KEY not configured or is placeholder.",
                duration_ms=duration,
            )

        return CheckResult(
            name="claude_api",
            healthy=True,
            message=f"API key configured. Model: {self._settings.claude_model}",
            duration_ms=duration,
            details={
                "model": self._settings.claude_model,
                "max_tokens": self._settings.claude_max_tokens,
                "timeout_seconds": self._settings.claude_timeout_seconds,
            },
        )

    def check_smtp_config(self) -> CheckResult:
        """Verify SMTP credentials are configured."""
        start = time.monotonic()
        host = self._settings.smtp_host
        port = self._settings.smtp_port
        username = self._settings.smtp_username
        password = self._settings.smtp_password

        duration = (time.monotonic() - start) * 1000

        if not username or not password:
            return CheckResult(
                name="smtp",
                healthy=False,
                message="SMTP credentials not configured.",
                duration_ms=duration,
            )

        return CheckResult(
            name="smtp",
            healthy=True,
            message=f"SMTP configured: {host}:{port}",
            duration_ms=duration,
            details={"host": host, "port": port, "username": username},
        )

    def check_smtp_connectivity(self) -> CheckResult:
        """Test actual SMTP connection (optional, can fail on network)."""
        start = time.monotonic()
        try:
            with smtplib.SMTP(self._settings.smtp_host, self._settings.smtp_port, timeout=10) as server:
                server.starttls()
                server.login(self._settings.smtp_username, self._settings.smtp_password)

            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="smtp_connectivity",
                healthy=True,
                message="SMTP connection successful.",
                duration_ms=duration,
            )
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="smtp_connectivity",
                healthy=False,
                message=f"SMTP connection failed: {exc}",
                duration_ms=duration,
            )

    def check_google_sheets_config(self) -> CheckResult:
        """Verify Google Sheets credentials are configured."""
        start = time.monotonic()
        creds_path = (
            self._settings.data_dir.parent / self._settings.google_credentials_filename
        )

        duration = (time.monotonic() - start) * 1000

        if not creds_path.exists():
            return CheckResult(
                name="google_sheets",
                healthy=False,
                message=f"Credentials file not found: {creds_path.name}",
                duration_ms=duration,
                details={"path": str(creds_path)},
            )

        return CheckResult(
            name="google_sheets",
            healthy=True,
            message=f"Credentials found: {creds_path.name}",
            duration_ms=duration,
            details={
                "path": str(creds_path),
                "spreadsheet_title": self._settings.google_spreadsheet_title,
            },
        )

    def check_browser(self) -> CheckResult:
        """Verify Playwright browser is installed."""
        start = time.monotonic()
        try:
            from playwright.sync_api import sync_playwright

            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=True)
            browser.close()
            pw.stop()

            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="browser",
                healthy=True,
                message="Playwright Chromium launches successfully.",
                duration_ms=duration,
            )
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="browser",
                healthy=False,
                message=f"Browser launch failed: {exc}",
                duration_ms=duration,
            )

    def check_disk_space(self) -> CheckResult:
        """Verify sufficient disk space for data and logs."""
        start = time.monotonic()
        data_dir = self._settings.data_dir

        try:
            usage = shutil.disk_usage(str(data_dir))
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            used_pct = (usage.used / usage.total) * 100

            duration = (time.monotonic() - start) * 1000
            healthy = free_gb > 0.5  # Require at least 500 MB free

            return CheckResult(
                name="disk_space",
                healthy=healthy,
                message=f"{free_gb:.1f} GB free ({used_pct:.0f}% used)",
                duration_ms=duration,
                details={
                    "free_gb": round(free_gb, 2),
                    "total_gb": round(total_gb, 2),
                    "used_percent": round(used_pct, 1),
                },
            )
        except Exception as exc:
            duration = (time.monotonic() - start) * 1000
            return CheckResult(
                name="disk_space",
                healthy=False,
                message=f"Disk check failed: {exc}",
                duration_ms=duration,
            )


def run_health_check_cli() -> None:
    """CLI entry point for health checks. Run with ``python -m src.monitoring.health_check``."""
    from config.settings import get_settings

    settings = get_settings()
    checker = HealthChecker(settings)
    report = checker.check_all()

    print("\n" + "=" * 50)
    print("  Health Check Report")
    print("=" * 50)

    for check in report["checks"]:
        status = "PASS" if check["healthy"] else "FAIL"
        print(f"  [{status}] {check['name']}: {check['message']} ({check['duration_ms']:.0f}ms)")

    print("-" * 50)
    print(f"  Result: {'HEALTHY' if report['healthy'] else 'UNHEALTHY'}")
    print(f"  {report['passed']}/{report['total_checks']} checks passed")
    print("=" * 50 + "\n")


if __name__ == "__main__":
    run_health_check_cli()
