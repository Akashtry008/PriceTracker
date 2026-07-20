"""Jinja2 template loading and rendering abstraction.

TemplateEngine owns all interaction with the Jinja2 Environment.
Other components request rendered output through this class without
importing Jinja2 directly — making it easy to swap engines or add
caching later.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from loguru import logger


class TemplateEngine:
    """Thin wrapper around Jinja2 for loading and rendering templates.

    Args:
        template_dir: Absolute path to the directory containing
            ``.html`` and ``.css`` template files.
    """

    def __init__(self, template_dir: str | Path) -> None:
        self._template_dir = Path(template_dir)
        self._env = Environment(
            loader=FileSystemLoader(str(self._template_dir)),
            autoescape=select_autoescape(["html"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        logger.debug("TemplateEngine initialised: {}", self._template_dir)

    def render(self, template_name: str, context: dict) -> str:
        """Render a template to a string.

        Args:
            template_name: Filename of the template (e.g. ``base_template.html``).
            context: Dictionary of variables available in the template.

        Returns:
            Rendered HTML string.

        Raises:
            jinja2.TemplateNotFound: If the template file does not exist.
            jinja2.TemplateError: On syntax or rendering errors.
        """
        template = self._env.get_template(template_name)
        rendered = template.render(**context)
        logger.debug(
            "Rendered template '{}' ({} bytes)", template_name, len(rendered)
        )
        return rendered
