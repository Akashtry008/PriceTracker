"""Business rule engine — generates typed ChangeEvents from raw comparisons."""

from __future__ import annotations

from dataclasses import dataclass

from src.models.change_event import ChangeEvent, EventType, Severity
from src.services.comparison_engine import ComparisonResult, ProductComparison


@dataclass
class ChangeDetectorConfig:
    """Configurable thresholds for change detection."""

    price_change_threshold: float = 10.0
    marketplace_gap_threshold: float = 15.0

    severity_low_max_pct: float = 5.0
    severity_medium_max_pct: float = 15.0
    severity_high_max_pct: float = 25.0


class ChangeDetector:
    """Applies business rules to raw comparison data to generate events.

    Args:
        config: Configurable thresholds for detection rules.
    """

    def __init__(self, config: ChangeDetectorConfig | None = None) -> None:
        self._config = config or ChangeDetectorConfig()

    def detect(
        self,
        comparison: ComparisonResult,
        run_id: int,
    ) -> list[ChangeEvent]:
        """Generate change events from a ComparisonResult.

        Args:
            comparison: Raw comparison data from ComparisonEngine.
            run_id: Current pipeline run ID.

        Returns:
            List of ChangeEvent records to persist.
        """
        events: list[ChangeEvent] = []

        for product in comparison.products:
            if product.is_new:
                events.append(self._new_product_event(product, run_id))
                continue

            if product.is_removed:
                events.append(self._removed_product_event(product, run_id))
                continue

            events.extend(self._detect_price_events(product, run_id))
            events.extend(self._detect_stock_events(product, run_id))
            events.extend(self._detect_best_price_event(product, run_id))
            events.extend(self._detect_marketplace_gap_events(product, run_id))

        return events

    def _new_product_event(
        self, product: ProductComparison, run_id: int
    ) -> ChangeEvent:
        """Generate a NEW_PRODUCT event.

        Args:
            product: Product comparison with is_new=True.
            run_id: Current pipeline run ID.

        Returns:
            ChangeEvent for new product.
        """
        return ChangeEvent(
            run_id=run_id,
            sku=product.sku,
            event_type=EventType.NEW_PRODUCT,
            severity=Severity.LOW,
        )

    def _removed_product_event(
        self, product: ProductComparison, run_id: int
    ) -> ChangeEvent:
        """Generate a REMOVED_PRODUCT event.

        Args:
            product: Product comparison with is_removed=True.
            run_id: Current pipeline run ID.

        Returns:
            ChangeEvent for removed product.
        """
        return ChangeEvent(
            run_id=run_id,
            sku=product.sku,
            event_type=EventType.REMOVED_PRODUCT,
            severity=Severity.HIGH,
        )

    def _detect_price_events(
        self, product: ProductComparison, run_id: int
    ) -> list[ChangeEvent]:
        """Detect per-marketplace price changes above threshold.

        Args:
            product: Product comparison with marketplace diffs.
            run_id: Current pipeline run ID.

        Returns:
            List of price-related ChangeEvents.
        """
        events: list[ChangeEvent] = []

        for diff in product.marketplace_diffs:
            if diff.price_change_pct is None:
                continue

            pct = diff.price_change_pct
            threshold = self._config.price_change_threshold

            if pct < -threshold:
                severity = self._classify_severity(abs(pct))
                events.append(
                    ChangeEvent(
                        run_id=run_id,
                        sku=product.sku,
                        event_type=EventType.PRICE_DROP,
                        old_value=f"{diff.old_price}",
                        new_value=f"{diff.new_price}",
                        marketplace=diff.marketplace,
                        severity=severity,
                    )
                )
            elif pct > threshold:
                severity = self._classify_severity(abs(pct))
                events.append(
                    ChangeEvent(
                        run_id=run_id,
                        sku=product.sku,
                        event_type=EventType.PRICE_INCREASE,
                        old_value=f"{diff.old_price}",
                        new_value=f"{diff.new_price}",
                        marketplace=diff.marketplace,
                        severity=severity,
                    )
                )

        return events

    def _detect_stock_events(
        self, product: ProductComparison, run_id: int
    ) -> list[ChangeEvent]:
        """Detect stock transitions (in-stock to out-of-stock and vice versa).

        Args:
            product: Product comparison with marketplace diffs.
            run_id: Current pipeline run ID.

        Returns:
            List of stock-related ChangeEvents.
        """
        events: list[ChangeEvent] = []

        for diff in product.marketplace_diffs:
            if not diff.stock_changed:
                continue

            if diff.old_in_stock and not diff.new_in_stock:
                events.append(
                    ChangeEvent(
                        run_id=run_id,
                        sku=product.sku,
                        event_type=EventType.OUT_OF_STOCK,
                        old_value="IN_STOCK",
                        new_value="OUT_OF_STOCK",
                        marketplace=diff.marketplace,
                        severity=Severity.CRITICAL,
                    )
                )
            elif not diff.old_in_stock and diff.new_in_stock:
                events.append(
                    ChangeEvent(
                        run_id=run_id,
                        sku=product.sku,
                        event_type=EventType.BACK_IN_STOCK,
                        old_value="OUT_OF_STOCK",
                        new_value="IN_STOCK",
                        marketplace=diff.marketplace,
                        severity=Severity.MEDIUM,
                    )
                )

        return events

    def _detect_best_price_event(
        self, product: ProductComparison, run_id: int
    ) -> list[ChangeEvent]:
        """Detect changes in the overall best price across marketplaces.

        Args:
            product: Product comparison with best price data.
            run_id: Current pipeline run ID.

        Returns:
            List containing one BEST_PRICE_CHANGED event if applicable.
        """
        if not product.best_price_changed:
            return []

        return [
            ChangeEvent(
                run_id=run_id,
                sku=product.sku,
                event_type=EventType.BEST_PRICE_CHANGED,
                old_value=f"{product.old_best_price}",
                new_value=f"{product.new_best_price}",
                severity=Severity.MEDIUM,
            )
        ]

    def _detect_marketplace_gap_events(
        self, product: ProductComparison, run_id: int
    ) -> list[ChangeEvent]:
        """Detect cross-marketplace price gaps above threshold.

        Compares current prices across all marketplaces for this product.

        Args:
            product: Product comparison with marketplace diffs.
            run_id: Current pipeline run ID.

        Returns:
            List of marketplace gap ChangeEvents.
        """
        events: list[ChangeEvent] = []
        prices_with_marketplace: list[tuple[str, float]] = []

        for diff in product.marketplace_diffs:
            if diff.new_price is not None:
                prices_with_marketplace.append((diff.marketplace, diff.new_price))

        if len(prices_with_marketplace) < 2:
            return events

        prices_with_marketplace.sort(key=lambda x: x[1])
        lowest_mp, lowest_price = prices_with_marketplace[0]
        highest_mp, highest_price = prices_with_marketplace[-1]

        if lowest_price > 0:
            gap_pct = ((highest_price - lowest_price) / lowest_price) * 100
        else:
            gap_pct = 0.0

        if gap_pct >= self._config.marketplace_gap_threshold:
            severity = self._classify_severity(gap_pct)
            events.append(
                ChangeEvent(
                    run_id=run_id,
                    sku=product.sku,
                    event_type=EventType.MARKETPLACE_PRICE_GAP,
                    old_value=f"{lowest_price} ({lowest_mp})",
                    new_value=f"{highest_price} ({highest_mp})",
                    marketplace=None,
                    severity=severity,
                )
            )

        return events

    def _classify_severity(self, pct: float) -> Severity:
        """Classify a percentage change into a severity level.

        Args:
            pct: Absolute percentage change.

        Returns:
            Severity level (LOW, MEDIUM, HIGH, CRITICAL).
        """
        cfg = self._config
        if pct <= cfg.severity_low_max_pct:
            return Severity.LOW
        elif pct <= cfg.severity_medium_max_pct:
            return Severity.MEDIUM
        elif pct <= cfg.severity_high_max_pct:
            return Severity.HIGH
        return Severity.CRITICAL
