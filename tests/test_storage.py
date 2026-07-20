"""Unit tests for SQLite client, migrations, and all repositories."""

from __future__ import annotations

import pytest

from src.models.change_event import ChangeEvent, EventType, Severity
from src.models.normalized_product import MarketplaceRef, NormalizedProduct
from src.models.pipeline_run import PipelineRun, RunStatus
from src.storage.migrations import run_migrations
from src.storage.repositories.change_event_repository import ChangeEventRepository
from src.storage.repositories.normalized_product_repository import (
    NormalizedProductRepository,
)
from src.storage.repositories.pipeline_run_repository import PipelineRunRepository
from src.storage.repositories.snapshot_repository import SnapshotRepository
from src.storage.sqlite_client import SQLiteClient


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def client() -> SQLiteClient:
    """Create an in-memory SQLite client with migrations applied."""
    c = SQLiteClient(":memory:")
    run_migrations(c)
    yield c
    c.close()


@pytest.fixture
def run_repo(client: SQLiteClient) -> PipelineRunRepository:
    return PipelineRunRepository(client)


@pytest.fixture
def norm_repo(client: SQLiteClient) -> NormalizedProductRepository:
    return NormalizedProductRepository(client)


@pytest.fixture
def snap_repo(client: SQLiteClient) -> SnapshotRepository:
    return SnapshotRepository(client)


@pytest.fixture
def event_repo(client: SQLiteClient) -> ChangeEventRepository:
    return ChangeEventRepository(client)


def _make_run(**kwargs) -> PipelineRun:
    defaults = {"marketplaces_processed": 2, "normalized_products": 10}
    defaults.update(kwargs)
    return PipelineRun(**defaults)


def _make_product(sku: str = "DT-SUNSCREEN", **kwargs) -> NormalizedProduct:
    defaults = {
        "sku": sku,
        "canonical_name": "Dermatouch Sunscreen SPF 50",
        "brand": "Dermatouch",
        "size": "100ml",
        "variant": "SPF 50",
        "category": "Sunscreen",
        "confidence": 0.9,
    }
    defaults.update(kwargs)
    return NormalizedProduct(**defaults)


def _make_ref(marketplace: str = "Amazon", price: float = 549.0) -> MarketplaceRef:
    return MarketplaceRef(
        marketplace=marketplace,
        product_id=f"ID_{marketplace}",
        product_url=f"https://{marketplace.lower()}.in/p/1",
        selling_price=price,
        in_stock=True,
    )


def _make_event(sku: str = "DT-SUN", event_type: EventType = EventType.PRICE_DROP) -> ChangeEvent:
    return ChangeEvent(
        run_id=1,
        sku=sku,
        event_type=event_type,
        old_value="599.0",
        new_value="499.0",
        marketplace="Amazon",
        severity=Severity.MEDIUM,
    )


# ---------------------------------------------------------------------------
# SQLiteClient
# ---------------------------------------------------------------------------


class TestSQLiteClient:
    """Tests for SQLiteClient connection and transactions."""

    def test_in_memory_connection(self) -> None:
        c = SQLiteClient(":memory:")
        row = c.fetchone("SELECT 1 as v")
        assert row["v"] == 1
        c.close()

    def test_transaction_commit(self) -> None:
        c = SQLiteClient(":memory:")
        run_migrations(c)
        with c.transaction():
            c.execute(
                "INSERT INTO pipeline_runs (started_at, status) VALUES (?, ?)",
                ("2026-01-01T00:00:00", "COMPLETED"),
            )
        row = c.fetchone("SELECT COUNT(*) as c FROM pipeline_runs")
        assert row["c"] == 1
        c.close()

    def test_transaction_rollback(self) -> None:
        c = SQLiteClient(":memory:")
        run_migrations(c)
        try:
            with c.transaction():
                c.execute(
                    "INSERT INTO pipeline_runs (started_at, status) VALUES (?, ?)",
                    ("2026-01-01T00:00:00", "COMPLETED"),
                )
                raise ValueError("force rollback")
        except ValueError:
            pass
        row = c.fetchone("SELECT COUNT(*) as c FROM pipeline_runs")
        assert row["c"] == 0
        c.close()

    def test_context_manager(self) -> None:
        with SQLiteClient(":memory:") as c:
            row = c.fetchone("SELECT 42 as v")
            assert row["v"] == 42


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------


class TestMigrations:
    """Tests for schema migration system."""

    def test_tables_created(self, client: SQLiteClient) -> None:
        tables = client.fetchall(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        table_names = {t["name"] for t in tables}
        assert "pipeline_runs" in table_names
        assert "normalized_products" in table_names
        assert "product_snapshots" in table_names
        assert "change_events" in table_names
        assert "schema_versions" in table_names

    def test_idempotent(self, client: SQLiteClient) -> None:
        run_migrations(client)
        run_migrations(client)
        row = client.fetchone("SELECT MAX(version) as v FROM schema_versions")
        assert row["v"] == 1


# ---------------------------------------------------------------------------
# PipelineRunRepository
# ---------------------------------------------------------------------------


class TestPipelineRunRepository:
    """Tests for PipelineRunRepository CRUD."""

    def test_create_and_get(self, run_repo: PipelineRunRepository) -> None:
        run = _make_run()
        run_id = run_repo.create(run)
        fetched = run_repo.get_by_id(run_id)
        assert fetched is not None
        assert fetched.marketplaces_processed == 2

    def test_update(self, run_repo: PipelineRunRepository) -> None:
        run = _make_run()
        run_id = run_repo.create(run)
        run.id = run_id
        run.mark_completed()
        run_repo.update(run)
        fetched = run_repo.get_by_id(run_id)
        assert fetched.status == RunStatus.COMPLETED

    def test_get_latest_completed(self, run_repo: PipelineRunRepository) -> None:
        r1 = _make_run()
        r1_id = run_repo.create(r1)
        r1.id = r1_id
        r1.mark_completed()
        run_repo.update(r1)

        r2 = _make_run()
        r2_id = run_repo.create(r2)
        r2.id = r2_id
        r2.mark_completed()
        run_repo.update(r2)

        latest = run_repo.get_latest_completed()
        assert latest is not None
        assert latest.id == r2_id

    def test_count_completed(self, run_repo: PipelineRunRepository) -> None:
        assert run_repo.count_completed() == 0
        run = _make_run()
        rid = run_repo.create(run)
        run.id = rid
        run.mark_completed()
        run_repo.update(run)
        assert run_repo.count_completed() == 1

    def test_get_by_id_not_found(self, run_repo: PipelineRunRepository) -> None:
        assert run_repo.get_by_id(999) is None

    def test_update_without_id_raises(self, run_repo: PipelineRunRepository) -> None:
        with pytest.raises(ValueError, match="without an ID"):
            run_repo.update(PipelineRun())


# ---------------------------------------------------------------------------
# NormalizedProductRepository
# ---------------------------------------------------------------------------


class TestNormalizedProductRepository:
    """Tests for NormalizedProductRepository CRUD."""

    def test_insert_and_get_by_run(
        self, run_repo: PipelineRunRepository, norm_repo: NormalizedProductRepository
    ) -> None:
        rid = run_repo.create(_make_run())
        products = [_make_product("SKU1"), _make_product("SKU2")]
        norm_repo.insert_batch(rid, products)
        fetched = norm_repo.get_by_run(rid)
        assert len(fetched) == 2

    def test_count_by_run(
        self, run_repo: PipelineRunRepository, norm_repo: NormalizedProductRepository
    ) -> None:
        rid = run_repo.create(_make_run())
        norm_repo.insert_batch(rid, [_make_product("A"), _make_product("B")])
        assert norm_repo.count_by_run(rid) == 2

    def test_get_latest_by_sku(
        self, run_repo: PipelineRunRepository, norm_repo: NormalizedProductRepository
    ) -> None:
        r1 = _make_run()
        r1_id = run_repo.create(r1)
        r1.id = r1_id
        r1.mark_completed()
        run_repo.update(r1)

        norm_repo.insert_batch(r1_id, [_make_product("SKU1")])

        latest = norm_repo.get_latest_by_sku()
        assert "SKU1" in latest

    def test_empty_insert_is_noop(self, norm_repo: NormalizedProductRepository) -> None:
        norm_repo.insert_batch(1, [])


# ---------------------------------------------------------------------------
# SnapshotRepository
# ---------------------------------------------------------------------------


class TestSnapshotRepository:
    """Tests for SnapshotRepository CRUD."""

    def test_upsert_from_products(
        self,
        run_repo: PipelineRunRepository,
        norm_repo: NormalizedProductRepository,
        snap_repo: SnapshotRepository,
    ) -> None:
        rid = run_repo.create(_make_run())
        product = _make_product("SKU1")
        product.marketplaces = [_make_ref("Amazon"), _make_ref("Flipkart")]
        norm_repo.insert_batch(rid, [product])
        snap_repo.upsert_from_products(rid, [product])

        refs = snap_repo.get_by_run(rid)
        assert len(refs) == 2

    def test_get_latest_by_sku(
        self,
        run_repo: PipelineRunRepository,
        norm_repo: NormalizedProductRepository,
        snap_repo: SnapshotRepository,
    ) -> None:
        r1 = _make_run()
        r1_id = run_repo.create(r1)
        r1.id = r1_id
        r1.mark_completed()
        run_repo.update(r1)

        product = _make_product("SKU1")
        product.marketplaces = [_make_ref("Amazon")]
        norm_repo.insert_batch(r1_id, [product])
        snap_repo.upsert_from_products(r1_id, [product])

        latest = snap_repo.get_latest_by_sku()
        assert "SKU1" in latest
        assert len(latest["SKU1"]) == 1


# ---------------------------------------------------------------------------
# ChangeEventRepository
# ---------------------------------------------------------------------------


class TestChangeEventRepository:
    """Tests for ChangeEventRepository CRUD."""

    def _make_run(self, client: SQLiteClient) -> int:
        """Create a pipeline run and return its ID."""
        repo = PipelineRunRepository(client)
        run = _make_run()
        rid = repo.create(run)
        run.id = rid
        run.mark_completed()
        repo.update(run)
        return rid

    def test_insert_and_get_by_run(self, client: SQLiteClient, event_repo: ChangeEventRepository) -> None:
        rid = self._make_run(client)
        events = [_make_event("SKU1"), _make_event("SKU2", EventType.BACK_IN_STOCK)]
        event_repo.insert_batch(rid, events)
        fetched = event_repo.get_by_run(rid)
        assert len(fetched) == 2

    def test_get_by_type(self, client: SQLiteClient, event_repo: ChangeEventRepository) -> None:
        rid = self._make_run(client)
        event_repo.insert_batch(rid, [
            _make_event("A", EventType.PRICE_DROP),
            _make_event("B", EventType.OUT_OF_STOCK),
        ])
        drops = event_repo.get_by_run_and_type(rid, EventType.PRICE_DROP)
        assert len(drops) == 1

    def test_get_by_severity(self, client: SQLiteClient, event_repo: ChangeEventRepository) -> None:
        rid = self._make_run(client)
        event_repo.insert_batch(rid, [
            ChangeEvent(run_id=rid, sku="A", event_type=EventType.PRICE_DROP, severity=Severity.LOW),
            ChangeEvent(run_id=rid, sku="B", event_type=EventType.PRICE_DROP, severity=Severity.HIGH),
            ChangeEvent(run_id=rid, sku="C", event_type=EventType.OUT_OF_STOCK, severity=Severity.CRITICAL),
        ])
        high_plus = event_repo.get_by_severity(rid, Severity.HIGH)
        assert len(high_plus) == 2

    def test_count_by_run(self, client: SQLiteClient, event_repo: ChangeEventRepository) -> None:
        rid = self._make_run(client)
        assert event_repo.count_by_run(rid) == 0
        event_repo.insert_batch(rid, [_make_event()])
        assert event_repo.count_by_run(rid) == 1

    def test_empty_insert_is_noop(self, event_repo: ChangeEventRepository) -> None:
        event_repo.insert_batch(1, [])
