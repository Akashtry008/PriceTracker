"""End-to-end email notification pipeline.

EmailPipeline orchestrates: data → digest → subject → HTML → save → send.
It is the single callable entry point for email notifications and can
be invoked from CLI, n8n, or tests.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.email.email_builder import EmailBuilder
from src.email.email_models import EmailDigest
from src.email.email_sender import EmailResult, EmailSender, SmtpConfig
from src.email.html_renderer import HtmlRenderer
from src.email.template_engine import TemplateEngine
from src.models.change_event import ChangeEvent
from src.models.pipeline_run import PipelineRun


class EmailPipeline:
    """Orchestrates email digest construction and delivery.

    Args:
        brand_name: Configured brand name (e.g. "Dermatouch").
        app_version: Application version string.
        template_dir: Path to the directory containing Jinja2 templates.
        output_dir: Directory where ``sample_email.html`` is saved.
        smtp_config: SMTP connection parameters (or ``None`` to skip sending).
        email_to: Recipient email address (or ``None`` to skip sending).
        email_enabled: Whether to actually send emails via SMTP.
    """

    def __init__(
        self,
        brand_name: str,
        app_version: str = "1.0.0",
        template_dir: str | Path | None = None,
        output_dir: str | Path | None = None,
        smtp_config: SmtpConfig | None = None,
        email_to: str | None = None,
        email_enabled: bool = True,
    ) -> None:
        if template_dir is None:
            template_dir = Path(__file__).resolve().parent.parent / "email" / "assets"
        if output_dir is None:
            output_dir = Path(__file__).resolve().parent.parent.parent / "outputs"

        self._template_dir = Path(template_dir)
        self._output_dir = Path(output_dir)
        self._builder = EmailBuilder(brand_name, app_version)
        self._renderer = HtmlRenderer(TemplateEngine(self._template_dir))
        self._smtp_config = smtp_config
        self._email_to = email_to
        self._email_enabled = email_enabled

    def run(
        self,
        current_run: PipelineRun,
        events: list[ChangeEvent],
        dashboard_url: str | None = None,
        previous_run: PipelineRun | None = None,
    ) -> EmailResult | None:
        """Execute the full email pipeline.

        Steps:
            1. Build EmailDigest from run data and events.
            2. Render HTML from digest via Jinja2.
            3. Always save ``sample_email.html`` to output directory.
            4. If ``email_enabled`` and events exist, send via SMTP.

        Args:
            current_run: The completed pipeline run.
            events: Change events detected.
            dashboard_url: Optional Google Sheets dashboard URL.
            previous_run: Optional previous run.

        Returns:
            EmailResult if email was sent, else ``None``.
        """
        logger.info("Starting email pipeline for run {}...", current_run.id)

        digest = self._builder.build(current_run, events, dashboard_url, previous_run)
        html = self._renderer.render(digest)
        self._save_sample(html)

        result: EmailResult | None = None
        if self._email_enabled and events and self._smtp_config and self._email_to:
            result = self._send(digest.subject, html)
        else:
            if not events:
                logger.info("No events — skipping email send.")
            elif not self._email_enabled:
                logger.info("Email disabled — skipping send.")
            else:
                logger.warning("SMTP config or recipient missing — skipping send.")

        logger.info("Email pipeline complete.")
        return result

    def _save_sample(self, html: str) -> None:
        """Persist the rendered HTML to ``outputs/sample_email.html``.

        Always called, regardless of email_enabled.

        Args:
            html: Rendered HTML string.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self._output_dir / "sample_email.html"
        output_path.write_text(html, encoding="utf-8")
        logger.info("Saved sample email: {}", output_path)

    def _send(self, subject: str, html: str) -> EmailResult:
        """Send the email via SMTP.

        Args:
            subject: Email subject line.
            html: Rendered HTML string.

        Returns:
            EmailResult from the sender.
        """
        assert self._smtp_config is not None
        assert self._email_to is not None

        sender = EmailSender(self._smtp_config)
        return sender.send(self._email_to, subject, html)
