"""SMTP email delivery with TLS, retry, and timeout support.

EmailSender handles only transport concerns — authentication,
connection management, retry logic, and logging. It receives
a pre-rendered HTML string and does not import any email models,
templates, or rendering logic.
"""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from time import sleep

from loguru import logger
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)


@dataclass(frozen=True)
class SmtpConfig:
    """SMTP connection parameters.

    Attributes:
        host: SMTP server hostname (e.g. ``smtp.gmail.com``).
        port: SMTP server port (typically 587 for TLS).
        username: Authentication username / email.
        password: Authentication password or app password.
        from_email: Sender email address.
        use_tls: Whether to use STARTTLS.
        timeout_seconds: Socket timeout in seconds.
    """

    host: str
    port: int
    username: str
    password: str
    from_email: str
    use_tls: bool = True
    timeout_seconds: float = 30.0


@dataclass(frozen=True)
class EmailResult:
    """Outcome of a send attempt.

    Attributes:
        success: Whether the email was accepted by the SMTP server.
        recipient: Target email address.
        error: Error message if the send failed, else ``None``.
    """

    success: bool
    recipient: str
    error: str | None = None


class EmailSender:
    """Sends pre-rendered HTML emails via SMTP.

    Args:
        config: SMTP connection parameters.
        max_retries: Maximum number of send attempts (default 3).
    """

    def __init__(self, config: SmtpConfig, max_retries: int = 3) -> None:
        self._config = config
        self._max_retries = max_retries

    def send(
        self,
        to_email: str,
        subject: str,
        html_body: str,
    ) -> EmailResult:
        """Send an HTML email to the specified recipient.

        Uses tenacity for automatic retries with exponential back-off.
        Each attempt creates a fresh SMTP connection — no connection
        pooling — to avoid stale socket issues in long-running
        pipelines.

        Args:
            to_email: Recipient email address.
            subject: Email subject line.
            html_body: Complete HTML document string.

        Returns:
            EmailResult indicating success or failure.
        """

        @retry(
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type((smtplib.SMTPException, OSError)),
            reraise=True,
        )
        def _send_once() -> None:
            msg = MIMEMultipart("alternative")
            msg["From"] = self._config.from_email
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.attach(MIMEText(html_body, "html", "utf-8"))

            if self._config.port == 465:
                server = smtplib.SMTP_SSL(
                    self._config.host,
                    self._config.port,
                    timeout=self._config.timeout_seconds,
                )
            else:
                server = smtplib.SMTP(
                    self._config.host,
                    self._config.port,
                    timeout=self._config.timeout_seconds,
                )
                if self._config.use_tls:
                    server.starttls()

            with server:
                server.login(self._config.username, self._config.password)
                server.sendmail(self._config.from_email, [to_email], msg.as_string())

        try:
            logger.info("Sending email to {}...", to_email)
            _send_once()
            logger.info("Email delivered successfully to {}.", to_email)
            return EmailResult(success=True, recipient=to_email)
        except Exception as exc:
            error_msg = f"{type(exc).__name__}: {exc}"
            logger.error("Failed to send email to {}: {}", to_email, error_msg)
            return EmailResult(
                success=False, recipient=to_email, error=error_msg
            )
