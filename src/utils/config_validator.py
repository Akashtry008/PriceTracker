"""Configuration validation at startup.

Validates all settings before the pipeline runs. Fails fast with
clear error messages instead of crashing mid-run.

Usage::

    from src.utils.config_validator import validate_config

    errors = validate_config(settings)
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        sys.exit(1)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config.settings import Settings


@dataclass
class ValidationError:
    """A single validation error.

    Attributes:
        field: Setting field name.
        message: Human-readable error description.
        severity: ``error`` (blocks startup) or ``warning`` (non-blocking).
    """

    field: str
    message: str
    severity: str = "error"

    def __str__(self) -> str:
        prefix = "ERROR" if self.severity == "error" else "WARNING"
        return f"[{prefix}] {self.field}: {self.message}"


def validate_config(settings: Settings) -> list[ValidationError]:
    """Validate all application settings.

    Args:
        settings: Loaded settings instance.

    Returns:
        List of validation errors (empty if all valid).
    """
    errors: list[ValidationError] = []
    errors.extend(_validate_brand(settings))
    errors.extend(_validate_browser(settings))
    errors.extend(_validate_amazon(settings))
    errors.extend(_validate_claude(settings))
    errors.extend(_validate_smtp(settings))
    errors.extend(_validate_google_sheets(settings))
    errors.extend(_validate_directories(settings))
    errors.extend(_validate_thresholds(settings))
    return errors


def _validate_brand(s: Settings) -> list[ValidationError]:
    """Validate brand name settings."""
    errors = []
    if not s.brand_name or not s.brand_name.strip():
        errors.append(ValidationError("BRAND_NAME", "Brand name cannot be empty"))
    return errors


def _validate_browser(s: Settings) -> list[ValidationError]:
    """Validate browser/timeout settings."""
    errors = []
    if s.timeout_ms < 1000:
        errors.append(ValidationError("TIMEOUT", "Must be >= 1000ms"))
    if s.navigation_timeout_ms < s.timeout_ms:
        errors.append(
            ValidationError(
                "NAVIGATION_TIMEOUT",
                f"Navigation timeout ({s.navigation_timeout_ms}ms) "
                f"must be >= element timeout ({s.timeout_ms}ms)",
                severity="warning",
            )
        )
    if s.retry_attempts < 1:
        errors.append(ValidationError("RETRY_ATTEMPTS", "Must be >= 1"))
    if s.retry_wait_seconds < 0.5:
        errors.append(ValidationError("RETRY_WAIT_SECONDS", "Must be >= 0.5"))
    return errors


def _validate_amazon(s: Settings) -> list[ValidationError]:
    """Validate Amazon URL settings."""
    errors = []
    if not _is_valid_url(s.amazon_base_url):
        errors.append(ValidationError("AMAZON_BASE_URL", "Invalid URL format"))
    return errors


def _validate_claude(s: Settings) -> list[ValidationError]:
    """Validate Claude API settings."""
    errors = []
    key = s.anthropic_api_key
    if key and key != "your-api-key-here":
        if not key.startswith("sk-ant-"):
            errors.append(
                ValidationError(
                    "ANTHROPIC_API_KEY",
                    "Key should start with 'sk-ant-' (check format)",
                    severity="warning",
                )
            )
    if s.claude_max_tokens < 256:
        errors.append(ValidationError("CLAUDE_MAX_TOKENS", "Must be >= 256"))
    if s.claude_timeout_seconds < 10:
        errors.append(ValidationError("CLAUDE_TIMEOUT_SECONDS", "Must be >= 10"))
    if s.normalization_batch_size < 1:
        errors.append(
            ValidationError("NORMALIZATION_BATCH_SIZE", "Must be >= 1")
        )
    return errors


def _validate_smtp(s: Settings) -> list[ValidationError]:
    """Validate SMTP settings."""
    errors = []
    if not s.smtp_host:
        errors.append(ValidationError("SMTP_HOST", "SMTP host cannot be empty"))
    if not (1 <= s.smtp_port <= 65535):
        errors.append(ValidationError("SMTP_PORT", "Must be between 1 and 65535"))
    if s.email_enabled and (not s.smtp_username or not s.smtp_password):
        errors.append(
            ValidationError(
                "SMTP_USERNAME/SMTP_PASSWORD",
                "SMTP credentials required when EMAIL_ENABLED=True",
                severity="warning",
            )
        )
    if s.email_enabled and not s.email_from:
        errors.append(
            ValidationError(
                "EMAIL_FROM",
                "Sender email required when EMAIL_ENABLED=True",
                severity="warning",
            )
        )
    return errors


def _validate_google_sheets(s: Settings) -> list[ValidationError]:
    """Validate Google Sheets settings."""
    errors = []
    creds_path = s.data_dir.parent / s.google_credentials_filename
    if not creds_path.exists():
        errors.append(
            ValidationError(
                "GOOGLE_CREDENTIALS_FILENAME",
                f"Credentials file not found: {creds_path}",
                severity="warning",
            )
        )
    return errors


def _validate_directories(s: Settings) -> list[ValidationError]:
    """Validate directory paths."""
    errors = []
    for dir_attr, dir_path in [
        ("DATA_DIR", s.data_dir),
        ("LOGS_DIR", s.logs_dir),
    ]:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            errors.append(
                ValidationError(dir_attr, f"Cannot create directory: {exc}")
            )
    return errors


def _validate_thresholds(s: Settings) -> list[ValidationError]:
    """Validate business thresholds."""
    errors = []
    if s.price_change_threshold < 0:
        errors.append(
            ValidationError("PRICE_CHANGE_THRESHOLD", "Must be >= 0")
        )
    if s.marketplace_gap_threshold < 0:
        errors.append(
            ValidationError("MARKETPLACE_GAP_THRESHOLD", "Must be >= 0")
        )
    return errors


def _is_valid_url(url: str) -> bool:
    """Check if a string is a valid URL."""
    pattern = re.compile(
        r"^https?://"  # scheme
        r"(?:[\w-]+\.)+[\w-]+"  # domain
        r"(?::\d+)?"  # optional port
        r"(?:/[^\s]*)?$",  # optional path
        re.IGNORECASE,
    )
    return bool(pattern.match(url))


def print_validation_report(errors: list[ValidationError]) -> None:
    """Print a formatted validation report.

    Args:
        errors: List of validation errors.
    """
    if not errors:
        print("[OK] Configuration validated successfully.")
        return

    print("\n" + "=" * 60)
    print("  Configuration Validation Report")
    print("=" * 60)

    error_count = sum(1 for e in errors if e.severity == "error")
    warning_count = sum(1 for e in errors if e.severity == "warning")

    for err in errors:
        print(f"  {err}")

    print("-" * 60)
    print(f"  {error_count} error(s), {warning_count} warning(s)")
    if error_count > 0:
        print("  Fix errors before running the pipeline.")
    print("=" * 60 + "\n")
