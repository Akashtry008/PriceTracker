"""Convert an EmailDigest into a complete HTML document.

HtmlRenderer depends only on TemplateEngine and email_models.
It contains no SMTP logic, no business rules, and no file I/O —
making it trivially testable.
"""

from __future__ import annotations

from loguru import logger

from src.email.email_models import EmailDigest
from src.email.template_engine import TemplateEngine


class HtmlRenderer:
    """Renders an EmailDigest to a standalone HTML string.

    Args:
        engine: Initialised TemplateEngine instance.
    """

    def __init__(self, engine: TemplateEngine) -> None:
        self._engine = engine

    def render(self, digest: EmailDigest) -> str:
        """Render the digest to a complete HTML email document.

        Args:
            digest: EmailDigest containing all data for the email.

        Returns:
            Complete HTML string ready for SMTP delivery or file export.
        """
        context = {
            "brand_name": digest.brand_name,
            "subject": digest.subject,
            "run_id": digest.run_id,
            "run_timestamp": digest.run_timestamp,
            "run_duration": digest.run_duration,
            "marketplaces_processed": digest.marketplaces_processed,
            "summary": digest.summary,
            "sections": digest.sections,
            "dashboard": digest.dashboard,
            "claude_model": digest.claude_model,
            "app_version": digest.app_version,
            "git_commit": digest.git_commit,
        }

        html = self._engine.render("base_template.html", context)
        logger.info("HTML rendered ({} bytes)", len(html))
        return html
