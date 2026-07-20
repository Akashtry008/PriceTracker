"""Security: mask sensitive values in log output.

Prevents accidental leakage of API keys, passwords, and tokens in
logs, CI output, or shared debugging sessions.

Usage::

    from src.utils.secret_masker import SecretMasker

    masker = SecretMasker()
    clean = masker.mask("key=sk-ant-api03-abc123xyz")
    # -> "key=sk-ant-***REDACTED***"

    # Register custom patterns
    masker.add_pattern(r"token=(\\w+)", "token=***")
"""

from __future__ import annotations

import re
from typing import Any


class SecretMasker:
    """Redacts sensitive values from strings.

    Maintains a list of regex patterns. Each pattern's first
    capture group is replaced with ``***`` in output.
    """

    def __init__(self) -> None:
        self._patterns: list[tuple[re.Pattern[str], str]] = []
        self._known_secrets: set[str] = set()
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register patterns for known secret formats."""
        # Anthropic API keys: sk-ant-api03-...
        self.add_pattern(r"(sk-ant-)\w[\w-]+", r"\1***REDACTED***")
        # Generic API key patterns
        self.add_pattern(r"(api[_-]?key[=:]\s*)(\w{8,})", r"\1***REDACTED***")
        # Password patterns
        self.add_pattern(r"(password[=:]\s*)(\S+)", r"\1***REDACTED***")
        self.add_pattern(r"(passwd[=:]\s*)(\S+)", r"\1***REDACTED***")
        # SMTP credentials
        self.add_pattern(r"(smtp[_-]?pass\w*[=:]\s*)(\S+)", r"\1***REDACTED***")
        # Bearer tokens
        self.add_pattern(r"(Bearer\s+)(\w{20,})", r"\1***REDACTED***")
        # JWT tokens
        self.add_pattern(r"(eyJ\w+)\.\w+\.\w+", r"\1.***.***")
        # Google service account private key
        self.add_pattern(
            r"(-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----).*?(-----END\s+(RSA\s+)?PRIVATE\s+KEY-----)",
            r"\1***REDACTED***\2",
        )

    def add_pattern(self, pattern: str, replacement: str) -> None:
        """Register a custom redaction pattern.

        Args:
            pattern: Regex pattern with a capture group to mask.
            replacement: Replacement string (use \\1 for first capture group).
        """
        self._patterns.append((re.compile(pattern, re.IGNORECASE), replacement))

    def add_secret(self, secret: str) -> None:
        """Register a specific secret value to mask.

        Args:
            secret: The literal secret string to redact.
        """
        if secret and len(secret) > 4:
            self._known_secrets.add(secret)

    def mask(self, text: str) -> str:
        """Redact all sensitive values in a string.

        Args:
            text: Input string that may contain secrets.

        Returns:
            String with secrets replaced by ``***REDACTED***``.
        """
        result = text

        # Mask known literal secrets
        for secret in self._known_secrets:
            if secret in result:
                masked = secret[:4] + "***" + secret[-2:] if len(secret) > 6 else "***"
                result = result.replace(secret, masked)

        # Apply regex patterns
        for pattern, replacement in self._patterns:
            result = pattern.sub(replacement, result)

        return result

    def mask_dict(self, data: dict[str, Any]) -> dict[str, Any]:
        """Mask values in a dictionary (non-recursive for performance).

        Args:
            data: Dictionary potentially containing secrets.

        Returns:
            New dictionary with masked values.
        """
        masked = {}
        for key, value in data.items():
            if isinstance(value, str):
                masked[key] = self.mask(value)
            else:
                masked[key] = value
        return masked

    @classmethod
    def from_settings(cls, settings: Any) -> SecretMasker:
        """Create a masker pre-loaded with secrets from Settings.

        Args:
            settings: Settings instance with sensitive fields.

        Returns:
            SecretMasker with known secrets registered.
        """
        masker = cls()

        # Register all known secrets from settings
        secret_fields = [
            settings.anthropic_api_key,
            settings.smtp_password,
            settings.smtp_username,
            settings.email_from,
        ]
        for value in secret_fields:
            if value and value != "your-api-key-here":
                masker.add_secret(value)

        return masker
