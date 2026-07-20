"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: price-tracker/
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")


class Settings(BaseSettings):
    """Central configuration for the price tracker discovery pipeline.

    All runtime values are sourced from environment variables or ``.env``.
    Defaults are suitable for local Amazon India discovery runs.
    """

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    brand_name: str = Field(default="Dermatouch", alias="BRAND_NAME")
    max_pages: int = Field(default=5, ge=1, alias="MAX_PAGES")
    headless: bool = Field(default=True, alias="HEADLESS")
    browser_type: str = Field(default="chromium", alias="BROWSER_TYPE")
    timeout_ms: int = Field(default=30_000, ge=1_000, alias="TIMEOUT")
    navigation_timeout_ms: int = Field(
        default=60_000, ge=1_000, alias="NAVIGATION_TIMEOUT"
    )
    retry_attempts: int = Field(default=3, ge=1, alias="RETRY_ATTEMPTS")
    retry_wait_seconds: float = Field(default=2.0, ge=0.5, alias="RETRY_WAIT_SECONDS")

    amazon_base_url: str = Field(
        default="https://www.amazon.in", alias="AMAZON_BASE_URL"
    )
    amazon_search_path: str = Field(default="/s", alias="AMAZON_SEARCH_PATH")

    user_agent: str = Field(
        default=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        alias="USER_AGENT",
    )

    data_dir: Path = Field(default=PROJECT_ROOT / "data", alias="DATA_DIR")
    logs_dir: Path = Field(default=PROJECT_ROOT / "logs", alias="LOGS_DIR")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    amazon_csv_filename: str = Field(
        default="amazon_products.csv", alias="AMAZON_CSV_FILENAME"
    )
    amazon_json_filename: str = Field(
        default="amazon_products.json", alias="AMAZON_JSON_FILENAME"
    )

    amazon_snapshots_csv_filename: str = Field(
        default="amazon_snapshots.csv", alias="AMAZON_SNAPSHOTS_CSV_FILENAME"
    )
    amazon_snapshots_json_filename: str = Field(
        default="amazon_snapshots.json", alias="AMAZON_SNAPSHOTS_JSON_FILENAME"
    )

    flipkart_base_url: str = Field(
        default="https://www.flipkart.com", alias="FLIPKART_BASE_URL"
    )
    flipkart_search_path: str = Field(default="/search", alias="FLIPKART_SEARCH_PATH")

    flipkart_csv_filename: str = Field(
        default="flipkart_products.csv", alias="FLIPKART_CSV_FILENAME"
    )
    flipkart_json_filename: str = Field(
        default="flipkart_products.json", alias="FLIPKART_JSON_FILENAME"
    )

    flipkart_snapshots_csv_filename: str = Field(
        default="flipkart_snapshots.csv", alias="FLIPKART_SNAPSHOTS_CSV_FILENAME"
    )
    flipkart_snapshots_json_filename: str = Field(
        default="flipkart_snapshots.json", alias="FLIPKART_SNAPSHOTS_JSON_FILENAME"
    )

    # Nykaa settings
    nykaa_base_url: str = Field(
        default="https://www.nykaa.com", alias="NYKAA_BASE_URL"
    )
    nykaa_search_path: str = Field(
        default="/search/result/", alias="NYKAA_SEARCH_PATH"
    )
    nykaa_csv_filename: str = Field(
        default="nykaa_products.csv", alias="NYKAA_CSV_FILENAME"
    )
    nykaa_json_filename: str = Field(
        default="nykaa_products.json", alias="NYKAA_JSON_FILENAME"
    )
    nykaa_snapshots_csv_filename: str = Field(
        default="nykaa_snapshots.csv", alias="NYKAA_SNAPSHOTS_CSV_FILENAME"
    )
    nykaa_snapshots_json_filename: str = Field(
        default="nykaa_snapshots.json", alias="NYKAA_SNAPSHOTS_JSON_FILENAME"
    )

    # Myntra settings
    myntra_base_url: str = Field(
        default="https://www.myntra.com", alias="MYNTRA_BASE_URL"
    )
    myntra_search_path: str = Field(default="/search", alias="MYNTRA_SEARCH_PATH")
    myntra_csv_filename: str = Field(
        default="myntra_products.csv", alias="MYNTRA_CSV_FILENAME"
    )
    myntra_json_filename: str = Field(
        default="myntra_products.json", alias="MYNTRA_JSON_FILENAME"
    )
    myntra_snapshots_csv_filename: str = Field(
        default="myntra_snapshots.csv", alias="MYNTRA_SNAPSHOTS_CSV_FILENAME"
    )
    myntra_snapshots_json_filename: str = Field(
        default="myntra_snapshots.json", alias="MYNTRA_SNAPSHOTS_JSON_FILENAME"
    )

    # JioMart settings (stub — not yet implemented)
    jiomart_base_url: str = Field(
        default="https://www.jiomart.com", alias="JIOMART_BASE_URL"
    )
    jiomart_search_path: str = Field(
        default="/search/", alias="JIOMART_SEARCH_PATH"
    )

    # Blinkit settings (stub — not yet implemented)
    blinkit_base_url: str = Field(
        default="https://www.blinkit.com", alias="BLINKIT_BASE_URL"
    )
    blinkit_search_path: str = Field(
        default="/search", alias="BLINKIT_SEARCH_PATH"
    )

    # Zepto settings (stub — not yet implemented)
    zepto_base_url: str = Field(
        default="https://www.zepto.in", alias="ZEPTO_BASE_URL"
    )
    zepto_search_path: str = Field(
        default="/search", alias="ZEPTO_SEARCH_PATH"
    )

    # FirstCry settings (stub — not yet implemented)
    firstcry_base_url: str = Field(
        default="https://www.firstcry.com", alias="FIRSTCRY_BASE_URL"
    )
    firstcry_search_path: str = Field(
        default="/search", alias="FIRSTCRY_SEARCH_PATH"
    )

    # Flipkart Minutes settings (stub — not yet implemented)
    flipkart_minutes_base_url: str = Field(
        default="https://www.flipkart.com", alias="FLIPKART_MINUTES_BASE_URL"
    )
    flipkart_minutes_search_path: str = Field(
        default="/search", alias="FLIPKART_MINUTES_SEARCH_PATH"
    )

    # Claude API settings
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    claude_model: str = Field(
        default="claude-sonnet-4-20250514", alias="CLAUDE_MODEL"
    )
    claude_max_tokens: int = Field(
        default=8192, ge=256, alias="CLAUDE_MAX_TOKENS"
    )
    claude_timeout_seconds: float = Field(
        default=120.0, ge=10.0, alias="CLAUDE_TIMEOUT_SECONDS"
    )
    claude_max_retries: int = Field(default=2, ge=0, alias="CLAUDE_MAX_RETRIES")
    normalization_batch_size: int = Field(
        default=20, ge=1, alias="NORMALIZATION_BATCH_SIZE"
    )

    normalized_csv_filename: str = Field(
        default="normalized_products.csv", alias="NORMALIZED_CSV_FILENAME"
    )
    normalized_json_filename: str = Field(
        default="normalized_products.json", alias="NORMALIZED_JSON_FILENAME"
    )

    # Phase 5 — comparison & storage
    database_filename: str = Field(
        default="pricetracker.db", alias="DATABASE_FILENAME"
    )
    change_events_csv_filename: str = Field(
        default="change_events.csv", alias="CHANGE_EVENTS_CSV_FILENAME"
    )
    change_events_json_filename: str = Field(
        default="change_events.json", alias="CHANGE_EVENTS_JSON_FILENAME"
    )
    price_change_threshold: float = Field(
        default=10.0, ge=0.0, alias="PRICE_CHANGE_THRESHOLD"
    )
    marketplace_gap_threshold: float = Field(
        default=15.0, ge=0.0, alias="MARKETPLACE_GAP_THRESHOLD"
    )

    # Phase 6 — Google Sheets
    google_credentials_filename: str = Field(
        default="credentials.json", alias="GOOGLE_CREDENTIALS_FILENAME"
    )
    google_spreadsheet_title: str = Field(
        default="PriceTracker Dashboard", alias="GOOGLE_SPREADSHEET_TITLE"
    )
    google_spreadsheet_url: str | None = Field(
        default=None, alias="GOOGLE_SPREADSHEET_URL"
    )
    google_drive_folder_id: str | None = Field(
        default=None, alias="GOOGLE_DRIVE_FOLDER_ID"
    )
    google_share_email: str | None = Field(
        default=None, alias="GOOGLE_SHARE_EMAIL"
    )

    # Phase 7 — Email notifications
    smtp_host: str = Field(default="smtp.gmail.com", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_username: str = Field(default="", alias="SMTP_USERNAME")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    email_from: str = Field(default="", alias="EMAIL_FROM")
    email_to: str = Field(default="", alias="EMAIL_TO")
    email_enabled: bool = Field(default=True, alias="EMAIL_ENABLED")
    email_output_filename: str = Field(
        default="sample_email.html", alias="EMAIL_OUTPUT_FILENAME"
    )

    @property
    def amazon_search_url(self) -> str:
        """Build the Amazon India search URL for the configured brand."""
        from urllib.parse import quote_plus

        query = quote_plus(self.brand_name.strip())
        return f"{self.amazon_base_url.rstrip('/')}{self.amazon_search_path}?k={query}"

    @property
    def amazon_csv_path(self) -> Path:
        """Absolute path for the Amazon products CSV output."""
        return self.data_dir / self.amazon_csv_filename

    @property
    def amazon_json_path(self) -> Path:
        """Absolute path for the Amazon products JSON output."""
        return self.data_dir / self.amazon_json_filename

    @property
    def amazon_snapshots_csv_path(self) -> Path:
        """Absolute path for the Amazon snapshots CSV output."""
        return self.data_dir / self.amazon_snapshots_csv_filename

    @property
    def amazon_snapshots_json_path(self) -> Path:
        """Absolute path for the Amazon snapshots JSON output."""
        return self.data_dir / self.amazon_snapshots_json_filename

    @property
    def flipkart_search_url(self) -> str:
        """Build the Flipkart India search URL for the configured brand."""
        from urllib.parse import quote_plus

        query = quote_plus(self.brand_name.strip())
        return f"{self.flipkart_base_url.rstrip('/')}{self.flipkart_search_path}?q={query}"

    @property
    def flipkart_csv_path(self) -> Path:
        """Absolute path for the Flipkart products CSV output."""
        return self.data_dir / self.flipkart_csv_filename

    @property
    def flipkart_json_path(self) -> Path:
        """Absolute path for the Flipkart products JSON output."""
        return self.data_dir / self.flipkart_json_filename

    @property
    def flipkart_snapshots_csv_path(self) -> Path:
        """Absolute path for the Flipkart snapshots CSV output."""
        return self.data_dir / self.flipkart_snapshots_csv_filename

    @property
    def flipkart_snapshots_json_path(self) -> Path:
        """Absolute path for the Flipkart snapshots JSON output."""
        return self.data_dir / self.flipkart_snapshots_json_filename

    @property
    def nykaa_search_url(self) -> str:
        """Build the Nykaa search URL for the configured brand."""
        from urllib.parse import quote_plus

        query = quote_plus(self.brand_name.strip())
        return f"{self.nykaa_base_url.rstrip('/')}{self.nykaa_search_path}?q={query}"

    @property
    def nykaa_csv_path(self) -> Path:
        """Absolute path for the Nykaa products CSV output."""
        return self.data_dir / self.nykaa_csv_filename

    @property
    def nykaa_json_path(self) -> Path:
        """Absolute path for the Nykaa products JSON output."""
        return self.data_dir / self.nykaa_json_filename

    @property
    def nykaa_snapshots_csv_path(self) -> Path:
        """Absolute path for the Nykaa snapshots CSV output."""
        return self.data_dir / self.nykaa_snapshots_csv_filename

    @property
    def nykaa_snapshots_json_path(self) -> Path:
        """Absolute path for the Nykaa snapshots JSON output."""
        return self.data_dir / self.nykaa_snapshots_json_filename

    @property
    def myntra_search_url(self) -> str:
        """Build the Myntra search URL for the configured brand."""
        from urllib.parse import quote_plus

        query = quote_plus(self.brand_name.strip())
        return f"{self.myntra_base_url.rstrip('/')}{self.myntra_search_path}?q={query}"

    @property
    def myntra_csv_path(self) -> Path:
        """Absolute path for the Myntra products CSV output."""
        return self.data_dir / self.myntra_csv_filename

    @property
    def myntra_json_path(self) -> Path:
        """Absolute path for the Myntra products JSON output."""
        return self.data_dir / self.myntra_json_filename

    @property
    def myntra_snapshots_csv_path(self) -> Path:
        """Absolute path for the Myntra snapshots CSV output."""
        return self.data_dir / self.myntra_snapshots_csv_filename

    @property
    def myntra_snapshots_json_path(self) -> Path:
        """Absolute path for the Myntra snapshots JSON output."""
        return self.data_dir / self.myntra_snapshots_json_filename

    @property
    def normalized_csv_path(self) -> Path:
        """Absolute path for the normalized products CSV output."""
        return self.data_dir / self.normalized_csv_filename

    @property
    def normalized_json_path(self) -> Path:
        """Absolute path for the normalized products JSON output."""
        return self.data_dir / self.normalized_json_filename

    @property
    def database_path(self) -> Path:
        """Absolute path for the SQLite database file."""
        return self.data_dir / self.database_filename

    @property
    def change_events_csv_path(self) -> Path:
        """Absolute path for the change events CSV output."""
        return self.data_dir / self.change_events_csv_filename

    @property
    def change_events_json_path(self) -> Path:
        """Absolute path for the change events JSON output."""
        return self.data_dir / self.change_events_json_filename


def get_settings() -> Settings:
    """Return a cached settings instance for the application."""
    return Settings()
