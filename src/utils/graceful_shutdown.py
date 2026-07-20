"""Graceful shutdown handler for the pipeline.

Coordinates clean shutdown across all components when receiving
SIGINT/SIGTERM: browser closes, SQLite commits, files flush,
email not duplicated.

Usage::

    shutdown = GracefulShutdown()

    # Register cleanup callbacks (LIFO order)
    shutdown.register("browser", close_browser, priority=10)
    shutdown.register("database", commit_database, priority=5)
    shutdown.register("files", flush_files, priority=1)

    # When signal received, all callbacks execute in reverse priority order
"""

from __future__ import annotations

import signal
import sys
import threading
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class _CleanupTask:
    """A registered cleanup callback.

    Attributes:
        name: Human-readable task name.
        callback: Function to call on shutdown.
        priority: Lower values execute first on shutdown (LIFO).
        args: Positional arguments for the callback.
        kwargs: Keyword arguments for the callback.
    """

    name: str
    callback: Callable[..., Any]
    priority: int = 0
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)


class GracefulShutdown:
    """Coordinates graceful shutdown across all pipeline components.

    Singleton pattern ensures one handler per process.
    """

    _instance: GracefulShutdown | None = None
    _lock_class = threading.Lock()

    def __new__(cls) -> GracefulShutdown:
        if cls._instance is None:
            with cls._lock_class:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._initialized = False
                    cls._instance = inst
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._tasks: list[_CleanupTask] = []
        self._executed = False
        self._shutdown_event = threading.Event()
        self._original_sigint: Any = None
        self._original_sigterm: Any = None

    def register(
        self,
        name: str,
        callback: Callable[..., Any],
        priority: int = 0,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Register a cleanup callback.

        Args:
            name: Unique name for the cleanup task.
            callback: Function to call on shutdown.
            priority: Lower values execute first.
            *args: Positional arguments for callback.
            **kwargs: Keyword arguments for callback.
        """
        # Remove existing task with same name
        self._tasks = [t for t in self._tasks if t.name != name]
        self._tasks.append(
            _CleanupTask(
                name=name,
                callback=callback,
                priority=priority,
                args=args,
                kwargs=kwargs,
            )
        )
        # Keep sorted by priority (ascending)
        self._tasks.sort(key=lambda t: t.priority)

    def unregister(self, name: str) -> None:
        """Remove a cleanup callback."""
        self._tasks = [t for t in self._tasks if t.name != name]

    def install_handlers(self) -> None:
        """Install signal handlers for SIGINT and SIGTERM."""
        self._original_sigint = signal.getsignal(signal.SIGINT)
        self._original_sigterm = signal.getsignal(signal.SIGTERM)

        def _handler(signum: int, _frame: Any) -> None:
            signal_name = signal.Signals(signum).name
            self._do_shutdown(signal_name)
            # Restore default handler and re-raise
            signal.signal(signal.SIGINT, self._original_sigint)
            signal.signal(signal.SIGTERM, self._original_sigterm)
            raise SystemExit(128 + signum)

        try:
            signal.signal(signal.SIGINT, _handler)
            signal.signal(signal.SIGTERM, _handler)
        except (ValueError, OSError):
            # Cannot set handlers on non-main threads
            pass

    def restore_handlers(self) -> None:
        """Restore original signal handlers."""
        try:
            if self._original_sigint is not None:
                signal.signal(signal.SIGINT, self._original_sigint)
            if self._original_sigterm is not None:
                signal.signal(signal.SIGTERM, self._original_sigterm)
        except (ValueError, OSError):
            pass

    def _do_shutdown(self, signal_name: str) -> None:
        """Execute all registered cleanup callbacks."""
        if self._executed:
            return
        self._executed = True

        from loguru import logger

        logger.warning("Shutdown initiated by {}", signal_name)

        for task in self._tasks:
            try:
                logger.debug("Running cleanup: {}", task.name)
                task.callback(*task.args, **task.kwargs)
            except Exception as exc:
                logger.error("Cleanup task '{}' failed: {}", task.name, exc)

        self._shutdown_event.set()
        logger.info("Graceful shutdown complete ({} tasks executed)", len(self._tasks))

    @property
    def is_shutting_down(self) -> bool:
        """Check if shutdown has been initiated."""
        return self._executed

    def wait(self, timeout: float | None = None) -> bool:
        """Block until shutdown completes.

        Args:
            timeout: Maximum seconds to wait.

        Returns:
            True if shutdown completed, False if timed out.
        """
        return self._shutdown_event.wait(timeout=timeout)

    @classmethod
    def reset_singleton(cls) -> None:
        """Reset the singleton instance (for testing)."""
        with cls._lock_class:
            if cls._instance is not None:
                cls._instance.restore_handlers()
                cls._instance._tasks.clear()
                cls._instance._executed = False
                cls._instance._shutdown_event.clear()
                cls._instance = None
