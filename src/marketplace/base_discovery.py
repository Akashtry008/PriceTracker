"""Abstract base class for marketplace product discovery engines.

Every marketplace discovery module (Amazon, Flipkart, etc.) extends
this class and implements ``discover()``. The interface guarantees
that all discovery engines return ``list[Product]`` regardless of
the underlying marketplace.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.product import Product


class BaseDiscoveryEngine(ABC):
    """Contract for marketplace discovery engines.

    Subclasses must implement:
        - ``discover()``: search + paginate → ``list[Product]``

    Subclasses should declare:
        - ``_marketplace_name``: the canonical marketplace string
          (e.g. ``"Amazon"``, ``"Flipkart"``) used in ``Product.marketplace``.

    The constructor signature ``(page, settings)`` is intentionally
    uniform so the ``MarketplaceFactory`` can instantiate any engine
    with the same arguments.
    """

    @property
    @abstractmethod
    def marketplace_name(self) -> str:
        """Return the canonical marketplace name for this engine.

        Must match the corresponding ``Marketplace`` enum value.
        """

    @abstractmethod
    def discover(self) -> list[Product]:
        """Search the marketplace for the configured brand and return products.

        Returns:
            List of ``Product`` records discovered across all result pages.
        """
