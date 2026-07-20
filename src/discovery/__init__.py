"""Discovery engines for marketplace product catalogs."""

from src.discovery.amazon_discovery import AmazonDiscoveryEngine
from src.discovery.flipkart_discovery import FlipkartDiscoveryEngine
from src.discovery.nykaa_discovery import NykaaDiscoveryEngine
from src.discovery.myntra_discovery import MyntraDiscoveryEngine

__all__ = [
    "AmazonDiscoveryEngine",
    "FlipkartDiscoveryEngine",
    "NykaaDiscoveryEngine",
    "MyntraDiscoveryEngine",
]
