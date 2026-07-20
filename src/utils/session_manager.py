"""Browser session persistence for avoiding repeated logins.

Saves and restores Playwright browser storage state (cookies,
localStorage) per marketplace. Stale sessions are silently discarded.

Usage::

    manager = SessionManager(settings)

    # Save session after login
    context = browser.new_context()
    # ... user logs in ...
    manager.save("amazon", context)

    # Restore session on next run
    context = manager.restore("amazon", browser)
    if context:
        # Session restored, no login needed
        page = context.new_page()
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from loguru import logger
from playwright.sync_api import Browser, BrowserContext


class SessionManager:
    """Manages browser session persistence per marketplace.

    Sessions are stored as Playwright storage state JSON files in
    a ``sessions/`` directory. Each marketplace gets its own file.

    Args:
        sessions_dir: Directory for session files. Default: ``data/sessions/``.
        max_age_seconds: Maximum session age before discard. Default: 24 hours.
    """

    def __init__(
        self,
        sessions_dir: Path | None = None,
        max_age_seconds: float = 86400.0,  # 24 hours
    ) -> None:
        self._sessions_dir = sessions_dir or Path("data/sessions")
        self._max_age = max_age_seconds
        self._sessions_dir.mkdir(parents=True, exist_ok=True)

    def _session_path(self, marketplace: str) -> Path:
        """Return the file path for a marketplace session."""
        safe_name = marketplace.lower().replace(" ", "_")
        return self._sessions_dir / f"{safe_name}.json"

    def save(self, marketplace: str, context: BrowserContext) -> bool:
        """Save browser storage state to disk.

        Args:
            marketplace: Marketplace identifier.
            context: Active Playwright BrowserContext.

        Returns:
            True if saved successfully.
        """
        try:
            path = self._session_path(marketplace)
            state = context.storage_state()

            # Add metadata
            state["_metadata"] = {
                "marketplace": marketplace,
                "saved_at": time.time(),
                "saved_at_iso": __import__("datetime").datetime.utcnow().isoformat(),
            }

            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2, ensure_ascii=False)

            logger.debug("Session saved for {}: {}", marketplace, path)
            return True

        except Exception as exc:
            logger.warning("Failed to save session for {}: {}", marketplace, exc)
            return False

    def restore(
        self,
        marketplace: str,
        browser: Browser,
        **context_options: Any,
    ) -> BrowserContext | None:
        """Restore a browser session from disk.

        Args:
            marketplace: Marketplace identifier.
            browser: Playwright Browser instance.
            **context_options: Additional BrowserContext options.

        Returns:
            BrowserContext with restored state, or None if unavailable/stale.
        """
        path = self._session_path(marketplace)

        if not path.exists():
            logger.debug("No saved session for {}", marketplace)
            return None

        try:
            # Check age
            state = json.loads(path.read_text(encoding="utf-8"))
            metadata = state.get("_metadata", {})
            saved_at = metadata.get("saved_at", 0)

            if time.time() - saved_at > self._max_age:
                logger.info(
                    "Session for {} is stale (>{:.0f}s old), discarding",
                    marketplace,
                    self._max_age,
                )
                self.clear(marketplace)
                return None

            # Restore context
            context = browser.new_context(storage_state=str(path), **context_options)
            logger.info("Session restored for {}", marketplace)
            return context

        except Exception as exc:
            logger.warning("Failed to restore session for {}: {}", marketplace, exc)
            self.clear(marketplace)
            return None

    def clear(self, marketplace: str) -> bool:
        """Delete a saved session.

        Args:
            marketplace: Marketplace identifier.

        Returns:
            True if deleted, False if not found.
        """
        path = self._session_path(marketplace)
        if path.exists():
            path.unlink()
            logger.debug("Session cleared for {}", marketplace)
            return True
        return False

    def clear_all(self) -> int:
        """Delete all saved sessions.

        Returns:
            Number of sessions deleted.
        """
        count = 0
        for path in self._sessions_dir.glob("*.json"):
            path.unlink()
            count += 1
        if count:
            logger.info("Cleared {} saved sessions", count)
        return count

    def list_sessions(self) -> dict[str, dict[str, Any]]:
        """List all saved sessions with metadata.

        Returns:
            Dict mapping marketplace name to session info.
        """
        sessions: dict[str, dict[str, Any]] = {}
        for path in self._sessions_dir.glob("*.json"):
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
                metadata = state.get("_metadata", {})
                marketplace = metadata.get("marketplace", path.stem)
                saved_at = metadata.get("saved_at", 0)
                age_seconds = time.time() - saved_at

                sessions[marketplace] = {
                    "path": str(path),
                    "age_hours": round(age_seconds / 3600, 1),
                    "is_stale": age_seconds > self._max_age,
                    "saved_at": metadata.get("saved_at_iso", "unknown"),
                }
            except Exception:
                sessions[path.stem] = {"path": str(path), "error": "corrupt"}

        return sessions
