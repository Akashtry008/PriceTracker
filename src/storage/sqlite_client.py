"""SQLite connection management with transaction support."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from loguru import logger


class SQLiteClient:
    """Manages SQLite connection lifecycle and transaction boundaries.

    Single responsibility: connection, transactions, graceful shutdown.
    No SQL outside repositories.

    Args:
        db_path: Path to the SQLite database file. Use ``:memory:`` for
            in-memory databases (testing).
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        self._connection: sqlite3.Connection | None = None
        self._ensure_connection()

    def _ensure_connection(self) -> sqlite3.Connection:
        """Create the connection if it does not exist."""
        if self._connection is None:
            self._connection = sqlite3.connect(self._db_path)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.execute("PRAGMA busy_timeout=5000")
            logger.debug("Opened SQLite connection: {}", self._db_path)
        return self._connection

    @property
    def connection(self) -> sqlite3.Connection:
        """Return the active database connection."""
        return self._ensure_connection()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        """Execute a single SQL statement.

        Args:
            sql: SQL statement with ``?`` placeholders.
            params: Parameter tuple.

        Returns:
            Cursor from the executed statement.
        """
        return self.connection.execute(sql, params)

    def executemany(self, sql: str, params: list[tuple[Any, ...]]) -> sqlite3.Cursor:
        """Execute a SQL statement against multiple parameter sets.

        Args:
            sql: SQL statement with ``?`` placeholders.
            params: List of parameter tuples.

        Returns:
            Cursor from the last executed statement.
        """
        return self.connection.executemany(sql, params)

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        """Execute a query and return a single row.

        Args:
            sql: SELECT statement.
            params: Parameter tuple.

        Returns:
            Single Row or None.
        """
        cursor = self.execute(sql, params)
        return cursor.fetchone()

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        """Execute a query and return all rows.

        Args:
            sql: SELECT statement.
            params: Parameter tuple.

        Returns:
            List of Row objects.
        """
        cursor = self.execute(sql, params)
        return cursor.fetchall()

    def transaction(self) -> _TransactionContext:
        """Return a context manager for explicit ACID transactions.

        Usage::

            with client.transaction():
                client.execute("INSERT ...")
                client.execute("UPDATE ...")
            # Auto-commits on success, rolls back on exception.
        """
        return _TransactionContext(self)

    def commit(self) -> None:
        """Commit the current transaction."""
        self.connection.commit()

    def rollback(self) -> None:
        """Roll back the current transaction."""
        self.connection.rollback()

    def close(self) -> None:
        """Close the database connection gracefully."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None
            logger.debug("Closed SQLite connection: {}", self._db_path)

    def __enter__(self) -> SQLiteClient:
        return self

    def __exit__(self, exc_type: type | None, exc_val: Exception | None, exc_tb: Any) -> None:
        self.close()


class _TransactionContext:
    """Context manager for ACID transactions with auto-commit/rollback.

    Args:
        client: The SQLiteClient instance.
    """

    def __init__(self, client: SQLiteClient) -> None:
        self._client = client

    def __enter__(self) -> SQLiteClient:
        return self._client

    def __exit__(self, exc_type: type | None, exc_val: Exception | None, exc_tb: Any) -> None:
        if exc_type is not None:
            self._client.rollback()
            logger.debug("Transaction rolled back due to: {}", exc_val)
        else:
            self._client.commit()
