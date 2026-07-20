"""Tests for Phase 9 marketplace settings."""

from __future__ import annotations

from config.settings import Settings


class TestMarketplaceSettings:
    """Tests for marketplace URL and path settings."""

    def test_nykaa_settings_default(self) -> None:
        s = Settings()
        assert s.nykaa_base_url == "https://www.nykaa.com"
        assert s.nykaa_search_path == "/search/result/"

    def test_nykaa_search_url_builds_correctly(self) -> None:
        s = Settings(brand_name="Dermatouch")
        url = s.nykaa_search_url
        assert "nykaa.com" in url
        assert "Dermatouch" in url or "Dermatouch" in url.lower()

    def test_myntra_settings_default(self) -> None:
        s = Settings()
        assert s.myntra_base_url == "https://www.myntra.com"
        assert s.myntra_search_path == "/search"

    def test_myntra_search_url_builds_correctly(self) -> None:
        s = Settings(brand_name="Dermatouch")
        url = s.myntra_search_url
        assert "myntra.com" in url
        assert "Dermatouch" in url or "Dermatouch" in url.lower()

    def test_stub_marketplace_urls(self) -> None:
        s = Settings()
        assert "jiomart.com" in s.jiomart_base_url
        assert "blinkit.com" in s.blinkit_base_url
        assert "zepto.in" in s.zepto_base_url
        assert "firstcry.com" in s.firstcry_base_url
        assert "flipkart.com" in s.flipkart_minutes_base_url

    def test_nykaa_csv_paths(self) -> None:
        s = Settings()
        assert s.nykaa_csv_path.name == "nykaa_products.csv"
        assert s.nykaa_json_path.name == "nykaa_products.json"
        assert s.nykaa_snapshots_csv_path.name == "nykaa_snapshots.csv"
        assert s.nykaa_snapshots_json_path.name == "nykaa_snapshots.json"

    def test_myntra_csv_paths(self) -> None:
        s = Settings()
        assert s.myntra_csv_path.name == "myntra_products.csv"
        assert s.myntra_json_path.name == "myntra_products.json"
        assert s.myntra_snapshots_csv_path.name == "myntra_snapshots.csv"
        assert s.myntra_snapshots_json_path.name == "myntra_snapshots.json"
