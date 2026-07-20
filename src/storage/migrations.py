"""Automatic schema migrations for the SQLite database.

Creates tables if they do not exist and applies versioned migrations
for schema evolution. Idempotent — safe to run on every startup.
"""

from __future__ import annotations

from loguru import logger

from src.storage.sqlite_client import SQLiteClient

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_versions (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'RUNNING',
    marketplaces_processed INTEGER NOT NULL DEFAULT 0,
    products_discovered INTEGER NOT NULL DEFAULT 0,
    snapshots_scraped INTEGER NOT NULL DEFAULT 0,
    normalized_products INTEGER NOT NULL DEFAULT 0,
    change_events_generated INTEGER NOT NULL DEFAULT 0,
    discovery_errors INTEGER NOT NULL DEFAULT 0,
    scraping_errors INTEGER NOT NULL DEFAULT 0,
    normalization_errors INTEGER NOT NULL DEFAULT 0,
    comparison_errors INTEGER NOT NULL DEFAULT 0,
    duration_ms REAL,
    git_commit TEXT,
    app_version TEXT,
    claude_model TEXT,
    metadata_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS normalized_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    sku TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT,
    size TEXT,
    variant TEXT,
    confidence REAL NOT NULL DEFAULT 1.0,
    normalized_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(id)
);

CREATE TABLE IF NOT EXISTS product_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    sku TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    product_id TEXT NOT NULL,
    product_url TEXT,
    price REAL,
    mrp REAL,
    discount REAL,
    stock TEXT NOT NULL DEFAULT 'UNKNOWN',
    currency TEXT NOT NULL DEFAULT 'INR',
    scraped_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(id)
);

CREATE TABLE IF NOT EXISTS change_events (
    event_id TEXT PRIMARY KEY,
    run_id INTEGER NOT NULL,
    sku TEXT NOT NULL,
    event_type TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    marketplace TEXT,
    severity TEXT NOT NULL DEFAULT 'LOW',
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_normalized_run_id ON normalized_products(run_id);
CREATE INDEX IF NOT EXISTS idx_normalized_sku ON normalized_products(sku);
CREATE INDEX IF NOT EXISTS idx_snapshots_run_id ON product_snapshots(run_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_sku ON product_snapshots(sku);
CREATE INDEX IF NOT EXISTS idx_events_run_id ON change_events(run_id);
CREATE INDEX IF NOT EXISTS idx_events_sku ON change_events(sku);
CREATE INDEX IF NOT EXISTS idx_events_type ON change_events(event_type);
"""


def run_migrations(client: SQLiteClient) -> None:
    """Apply all pending schema migrations.

    Creates tables if they do not exist. Checks the schema_versions
    table to avoid re-applying migrations.

    Args:
        client: Active SQLiteClient connection.
    """
    current = _get_schema_version(client)
    logger.debug("Current schema version: {}", current)

    if current < SCHEMA_VERSION:
        _apply_v1(client)
        _set_schema_version(client, SCHEMA_VERSION)
        logger.info("Schema migrated to version {}", SCHEMA_VERSION)
    else:
        logger.debug("Schema is up to date (version {}).", current)


def _get_schema_version(client: SQLiteClient) -> int:
    """Return the current schema version number.

    Args:
        client: Active SQLiteClient connection.

    Returns:
        Current schema version (0 if no version table exists).
    """
    row = client.fetchone(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_versions'"
    )
    if row is None:
        return 0
    row = client.fetchone("SELECT MAX(version) as v FROM schema_versions")
    if row is None or row["v"] is None:
        return 0
    return int(row["v"])


def _set_schema_version(client: SQLiteClient, version: int) -> None:
    """Record a new schema version.

    Args:
        client: Active SQLiteClient connection.
        version: Version number to record.
    """
    client.execute(
        "INSERT INTO schema_versions (version) VALUES (?)", (version,)
    )
    client.commit()


def _apply_v1(client: SQLiteClient) -> None:
    """Apply schema version 1: initial tables.

    Args:
        client: Active SQLiteClient connection.
    """
    client.connection.executescript(SCHEMA_SQL)
    client.commit()
    logger.debug("Applied schema v1: all tables created.")
