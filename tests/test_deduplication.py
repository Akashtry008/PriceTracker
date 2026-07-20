"""Unit tests for product deduplication."""

from datetime import datetime, timezone

from src.models.product import Product
from src.utils.file_handler import ProductFileHandler


def _make_product(asin: str, url: str, name: str = "Test Product") -> Product:
    return Product(
        marketplace="Amazon",
        product_id=asin,
        name=name,
        url=url,
        discovered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_deduplicate_by_asin() -> None:
    products = [
        _make_product("B0AAAA", "https://amazon.in/dp/B0AAAA"),
        _make_product("B0AAAA", "https://amazon.in/dp/B0AAAA", name="Duplicate"),
    ]
    result = ProductFileHandler.deduplicate_products(products)
    assert len(result) == 1


def test_deduplicate_preserves_order() -> None:
    first = _make_product("B0AAAA", "https://amazon.in/dp/B0AAAA", name="First")
    second = _make_product("B0BBBB", "https://amazon.in/dp/B0BBBB", name="Second")
    result = ProductFileHandler.deduplicate_products([first, second])
    assert [p.product_id for p in result] == ["B0AAAA", "B0BBBB"]
