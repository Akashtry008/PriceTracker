"""Thin wrapper around the Anthropic Claude API.

Handles authentication, timeout, retry, and structured JSON extraction.
Contains zero business logic — only API communication concerns.
"""

from __future__ import annotations

import json

from anthropic import Anthropic, APITimeoutError, APIStatusError
from loguru import logger


class ClaudeClient:
    """Anthropic Claude API client with retry and timeout support.

    Args:
        api_key: Anthropic API key.
        model: Claude model identifier.
        max_tokens: Maximum tokens in the response.
        timeout: Request timeout in seconds.
        max_retries: Maximum number of retry attempts on transient errors.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
        max_tokens: int = 8192,
        timeout: float = 120.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key:
            raise ValueError("Anthropic API key is required.")

        self._model = model
        self._max_tokens = max_tokens
        self._max_retries = max_retries
        self._client = Anthropic(
            api_key=api_key,
            timeout=timeout,
        )

    @property
    def model(self) -> str:
        """Return the configured model identifier."""
        return self._model

    def chat_json(self, system_prompt: str, user_message: str) -> dict:
        """Send a message and parse the response as JSON.

        Retries once on transient errors (timeout, 5xx). Raises on
        invalid JSON or non-retryable errors after exhausting retries.

        Args:
            system_prompt: System-level instructions for Claude.
            user_message: User message content.

        Returns:
            Parsed JSON dict from Claude's response.

        Raises:
            ValueError: If response cannot be parsed as valid JSON
                after retry attempts.
            RuntimeError: If the API returns a non-retryable error.
        """
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.messages.create(
                    model=self._model,
                    max_tokens=self._max_tokens,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_message}],
                )
                raw_text = response.content[0].text.strip()

                if raw_text.startswith("```"):
                    lines = raw_text.split("\n")
                    lines = lines[1:]
                    if lines and lines[-1].strip() == "```":
                        lines = lines[:-1]
                    raw_text = "\n".join(lines)

                return json.loads(raw_text)

            except json.JSONDecodeError as exc:
                last_error = exc
                logger.warning(
                    "Invalid JSON from Claude (attempt {}/{}): {}",
                    attempt + 1,
                    self._max_retries + 1,
                    exc,
                )
                continue

            except APITimeoutError as exc:
                last_error = exc
                logger.warning(
                    "Claude API timeout (attempt {}/{}): {}",
                    attempt + 1,
                    self._max_retries + 1,
                    exc,
                )
                continue

            except APIStatusError as exc:
                if exc.status_code >= 500:
                    last_error = exc
                    logger.warning(
                        "Claude API server error {} (attempt {}/{}): {}",
                        exc.status_code,
                        attempt + 1,
                        self._max_retries + 1,
                        exc,
                    )
                    continue
                raise RuntimeError(
                    f"Claude API error {exc.status_code}: {exc.message}"
                ) from exc

        raise ValueError(
            f"Failed to get valid JSON from Claude after "
            f"{self._max_retries + 1} attempts: {last_error}"
        )
