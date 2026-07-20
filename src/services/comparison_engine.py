"""Pure comparison engine — computes raw differences without business rules."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.models.normalized_product import MarketplaceRef, NormalizedProduct


@dataclass
class MarketplaceDiff:
    """Raw price/stock difference for a single marketplace listing."""

    marketplace: str
    old_price: float | None
    new_price: float | None
    price_change_pct: float | None
    old_in_stock: bool
    new_in_stock: bool
    stock_changed: bool


@dataclass
class ProductComparison:
    """Raw comparison result for one normalized product (by SKU)."""

    sku: str
    is_new: bool = False
    is_removed: bool = False
    marketplace_diffs: list[MarketplaceDiff] = field(default_factory=list)
    old_best_price: float | None = None
    new_best_price: float | None = None
    best_price_changed: bool = False


@dataclass
class ComparisonResult:
    """Aggregated comparison result for all products."""

    products: list[ProductComparison] = field(default_factory=list)
    new_products: list[str] = field(default_factory=list)
    removed_products: list[str] = field(default_factory=list)


class ComparisonEngine:
    """Computes raw differences between current and previous product states.

    Contains zero business logic — only math. Thresholds and event
    generation happen in ChangeDetector.
    """

    def compare(
        self,
        current: dict[str, NormalizedProduct],
        previous: dict[str, NormalizedProduct],
    ) -> ComparisonResult:
        """Compare current products against previous products.

        Args:
            current: SKU -> NormalizedProduct for the current run.
            previous: SKU -> NormalizedProduct for the previous run.

        Returns:
            ComparisonResult with all raw differences.
        """
        result = ComparisonResult()
        all_skus = set(current.keys()) | set(previous.keys())

        for sku in sorted(all_skus):
            curr = current.get(sku)
            prev = previous.get(sku)

            if curr is not None and prev is None:
                result.new_products.append(sku)
                result.products.append(
                    ProductComparison(sku=sku, is_new=True)
                )
                continue

            if curr is None and prev is not None:
                result.removed_products.append(sku)
                result.products.append(
                    ProductComparison(sku=sku, is_removed=True)
                )
                continue

            comparison = self._compare_product(sku, prev, curr)
            result.products.append(comparison)

        return result

    def _compare_product(
        self,
        sku: str,
        previous: NormalizedProduct,
        current: NormalizedProduct,
    ) -> ProductComparison:
        """Compare a single product across runs.

        Args:
            sku: Product SKU.
            previous: Previous run's NormalizedProduct.
            current: Current run's NormalizedProduct.

        Returns:
            ProductComparison with marketplace-level diffs.
        """
        comp = ProductComparison(sku=sku)

        prev_refs = {r.marketplace: r for r in previous.marketplaces}
        curr_refs = {r.marketplace: r for r in current.marketplaces}
        all_marketplaces = sorted(set(prev_refs.keys()) | set(curr_refs.keys()))

        prev_best = self._best_price(previous.marketplaces)
        curr_best = self._best_price(current.marketplaces)
        comp.old_best_price = prev_best
        comp.new_best_price = curr_best
        comp.best_price_changed = prev_best != curr_best

        for mp in all_marketplaces:
            old_ref = prev_refs.get(mp)
            new_ref = curr_refs.get(mp)

            if old_ref is not None and new_ref is not None:
                comp.marketplace_diffs.append(
                    self._diff_refs(mp, old_ref, new_ref)
                )
            elif old_ref is not None and new_ref is None:
                comp.marketplace_diffs.append(
                    MarketplaceDiff(
                        marketplace=mp,
                        old_price=old_ref.selling_price,
                        new_price=None,
                        price_change_pct=None,
                        old_in_stock=old_ref.in_stock,
                        new_in_stock=False,
                        stock_changed=True,
                    )
                )
            else:
                comp.marketplace_diffs.append(
                    MarketplaceDiff(
                        marketplace=mp,
                        old_price=None,
                        new_price=new_ref.selling_price if new_ref else None,
                        price_change_pct=None,
                        old_in_stock=False,
                        new_in_stock=new_ref.in_stock if new_ref else False,
                        stock_changed=True,
                    )
                )

        return comp

    @staticmethod
    def _diff_refs(
        marketplace: str,
        old: MarketplaceRef,
        new: MarketplaceRef,
    ) -> MarketplaceDiff:
        """Compute raw diff between two marketplace references.

        Args:
            marketplace: Marketplace name.
            old: Previous MarketplaceRef.
            new: Current MarketplaceRef.

        Returns:
            MarketplaceDiff with price change percentage.
        """
        price_change_pct: float | None = None
        if (
            old.selling_price is not None
            and new.selling_price is not None
            and old.selling_price > 0
        ):
            price_change_pct = (
                (new.selling_price - old.selling_price) / old.selling_price
            ) * 100

        return MarketplaceDiff(
            marketplace=marketplace,
            old_price=old.selling_price,
            new_price=new.selling_price,
            price_change_pct=round(price_change_pct, 2) if price_change_pct is not None else None,
            old_in_stock=old.in_stock,
            new_in_stock=new.in_stock,
            stock_changed=old.in_stock != new.in_stock,
        )

    @staticmethod
    def _best_price(refs: list[MarketplaceRef]) -> float | None:
        """Find the lowest non-None selling price across marketplace refs.

        Args:
            refs: List of MarketplaceRef records.

        Returns:
            Lowest price or None if no prices available.
        """
        prices = [r.selling_price for r in refs if r.selling_price is not None]
        return min(prices) if prices else None
