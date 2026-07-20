# Price Tracker — Multi-Marketplace Product Discovery & Price Scraper

Automated discovery and price/stock tracking across Indian e-commerce marketplaces. Plugin architecture supports Amazon, Flipkart, and 7 more marketplaces without modifying core business logic.

## Architecture

```
Brand Name
      │
      ▼
MarketplaceFactory ─────────────────────────────────────────────────────┐
      │                                                                  │
      ├── Amazon         ✅ Full implementation                          │
      │       └── Catalog → Scraper → Snapshots                          │
      │                                                                  │
      ├── Flipkart       ✅ Full implementation                          │
      │       └── Catalog → Scraper → Snapshots                          │
      │                                                                  │
      ├── Nykaa          ✅ Full implementation                          │
      │       └── Catalog → Scraper → Snapshots                          │
      │                                                                  │
      ├── Myntra         ✅ Full implementation                          │
      │       └── Catalog → Scraper → Snapshots                          │
      │                                                                  │
      ├── JioMart        ⏳ Stub (NotImplementedError)                   │
      ├── Blinkit        ⏳ Stub (quick-commerce)                        │
      ├── Zepto          ⏳ Stub (quick-commerce)                        │
      ├── FirstCry       ⏳ Stub                                         │
      └── FlipkartMinutes ⏳ Stub (Flipkart arm)                         │
                │                                                        │
                ▼                                                        │
      SnapshotExporter → CSV/JSON ──────────────────────────────────────┘
```

### Clean Architecture layers

| Layer | Module | Responsibility |
|-------|--------|----------------|
| Framework | `src/marketplace/marketplace_enum.py` | `Marketplace` enum (9 marketplaces) |
| Framework | `src/marketplace/base_discovery.py` | `BaseDiscoveryEngine` ABC |
| Framework | `src/marketplace/base_scraper.py` | `BaseMarketplaceScraper` ABC |
| Framework | `src/marketplace/marketplace_factory.py` | Factory routing by marketplace |
| Domain | `src/models/product.py` | Normalized `Product` schema |
| Domain | `src/models/product_snapshot.py` | `ProductSnapshot` + `StockStatus` |
| Domain | `src/models/normalized_product.py` | `NormalizedProduct` + `MarketplaceRef` |
| Use case | `src/discovery/amazon_discovery.py` | Amazon search + pagination |
| Use case | `src/discovery/flipkart_discovery.py` | Flipkart search + pagination |
| Use case | `src/discovery/nykaa_discovery.py` | Nykaa search + pagination |
| Use case | `src/discovery/myntra_discovery.py` | Myntra search + pagination |
| Use case | `src/scrapers/amazon_scraper.py` | Amazon price/stock scraping |
| Use case | `src/scrapers/flipkart_scraper.py` | Flipkart price/stock scraping |
| Use case | `src/scrapers/nykaa_scraper.py` | Nykaa price/stock scraping |
| Use case | `src/scrapers/myntra_scraper.py` | Myntra price/stock scraping |
| Use case | `src/parsers/amazon_product_parser.py` | Amazon DOM extraction |
| Use case | `src/parsers/flipkart_product_parser.py` | Flipkart DOM extraction |
| Use case | `src/parsers/nykaa_product_parser.py` | Nykaa DOM extraction |
| Use case | `src/parsers/myntra_product_parser.py` | Myntra DOM extraction |
| Service | `src/services/snapshot_exporter.py` | Snapshot CSV/JSON persistence |
| Utility | `src/utils/price_parser.py` | Shared price parsing |
| Utility | `src/utils/stock_classifier.py` | Shared stock status classification |
| Utility | `src/utils/navigation.py` | Shared Playwright navigation + retry |
| Infrastructure | `src/utils/browser.py` | Playwright lifecycle |
| Infrastructure | `src/utils/file_handler.py` | Discovery catalog persistence |
| Infrastructure | `src/utils/logger.py` | Loguru dual-sink logging |
| Config | `config/settings.py` | Environment-driven settings |

### How to add a new marketplace

1. Add enum value to `src/marketplace/marketplace_enum.py`
2. Create `src/parsers/{marketplace}_product_parser.py` — DOM extraction only (see Nykaa or Myntra parsers for reference)
3. Create `src/discovery/{marketplace}_discovery.py` — extends `BaseDiscoveryEngine`
4. Create `src/scrapers/{marketplace}_scraper.py` — extends `BaseMarketplaceScraper`
5. Register in `src/marketplace/marketplace_factory.py` — add 2 `if` branches (discovery + scraper)
6. Add settings to `config/settings.py` — base URL, search path, catalog/snapshot filenames
7. Add env vars to `.env`
8. Update `src/pipeline/full_pipeline.py` — add marketplace to `_get_catalog_paths()` and `_get_snapshot_paths()`

No changes to pipelines, storage, normalization, Sheets, email, or n8n required.

## How the Scraper Works

1. Loads the product catalog from `data/{marketplace}_products.csv`
2. Launches Chromium **once** via `BrowserManager`
3. Navigates to each product page sequentially using a single `Page`
4. Delegates all DOM extraction to the marketplace-specific parser
5. Returns `list[ProductSnapshot]` — the scraper never touches CSS selectors
6. Exports results to `data/{marketplace}_snapshots.csv` and `.json`

### Error Handling

- **Navigation failures** — retried with exponential backoff (Tenacity)
- **Captcha / 404 / parse errors** — logged, fallback snapshot with `None` values
- **Missing prices/MRP/stock** — gracefully defaults to `None` or `UNKNOWN`
- **Single product failure** — never crashes the pipeline; continues to next product

## How the Parser Works

Each marketplace has its own parser. All DOM knowledge is isolated inside the parser — the scraper never references CSS selectors.

**Amazon price extraction strategy (in priority order):**
1. JSON-LD structured data (`offers.price` / `lowPrice`)
2. Twitter meta tags (`twitter:data1`)
3. Stable element IDs (`#corePrice_feature_div`, `#apex_desktop`)
4. CSS fallback selectors (`a-offscreen` price spans)

**Flipkart price extraction strategy:**
1. JSON-LD structured data
2. Flipkart-specific price elements (`._30jeq3._16Jk6d`)
3. Fallback selectors

**Shared utilities** (`src/utils/`):
- `price_parser.py` — `₹1,499` → `1499.0`, `compute_discount()`
- `stock_classifier.py` — availability text → `StockStatus` enum
- `navigation.py` — tenacity-backed Playwright navigation retry

## Requirements

- Python 3.12+
- Windows / macOS / Linux

## Setup

```bash
# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Install Playwright Chromium browser
playwright install chromium

# Configure environment
copy .env.example .env       # Windows
# cp .env.example .env       # macOS/Linux
```

Edit `.env` to change `BRAND_NAME`, `MAX_PAGES`, `HEADLESS`, etc.

## Usage

### Unified CLI (Phase 3)

```bash
# List supported marketplaces
python run_marketplace.py --list

# Amazon: discover + scrape
python run_marketplace.py --marketplace amazon --phase all

# Flipkart: discover only
python run_marketplace.py --marketplace flipkart --phase discover

# Flipkart: scrape only (requires catalog from discovery)
python run_marketplace.py --marketplace flipkart --phase scrape
```

### Legacy entry points (still work)

```bash
python main.py        # Phase 1: Amazon discovery
python scrape.py      # Phase 2: Amazon scraping
```

### Full Pipeline CLI (Phase 8)

```bash
# Full pipeline with browser automation
python run_pipeline.py

# Skip browser (use existing CSV/JSON data)
python run_pipeline.py --skip-browser

# Skip Google Sheets + Email notifications
python run_pipeline.py --skip-sheets --skip-email

# JSON output only (for n8n)
python run_pipeline.py --json-only

# Combine flags
python run_pipeline.py --skip-browser --skip-sheets --json-only
```

### Run tests

```bash
python -m pytest tests/ -v
```

## Output

Files are written to `data/`:

| File | Marketplace | Description |
|------|-------------|-------------|
| `amazon_products.csv` | Amazon | Product catalog |
| `amazon_products.json` | Amazon | Same data as JSON array |
| `amazon_snapshots.csv` | Amazon | Price & stock snapshots |
| `amazon_snapshots.json` | Amazon | Same data as JSON array |
| `flipkart_products.csv` | Flipkart | Product catalog |
| `flipkart_products.json` | Flipkart | Same data as JSON array |
| `flipkart_snapshots.csv` | Flipkart | Price & stock snapshots |
| `flipkart_snapshots.json` | Flipkart | Same data as JSON array |
| `nykaa_products.csv` | Nykaa | Product catalog |
| `nykaa_products.json` | Nykaa | Same data as JSON array |
| `nykaa_snapshots.csv` | Nykaa | Price & stock snapshots |
| `nykaa_snapshots.json` | Nykaa | Same data as JSON array |
| `myntra_products.csv` | Myntra | Product catalog |
| `myntra_products.json` | Myntra | Same data as JSON array |
| `myntra_snapshots.csv` | Myntra | Price & stock snapshots |
| `myntra_snapshots.json` | Myntra | Same data as JSON array |
| `normalized_products.csv` | All | Cross-marketplace normalized products |
| `normalized_products.json` | All | Same data as JSON array |

### Snapshot columns

| Column | Description |
|--------|-------------|
| `marketplace` | Source marketplace (`Amazon`, `Flipkart`) |
| `product_id` | Marketplace-specific ID (ASIN, FSN) |
| `product_name` | Listing title |
| `product_url` | Canonical product page URL |
| `selling_price` | Current price (or `null`) |
| `mrp` | Maximum retail price (or `null`) |
| `discount_percent` | Computed discount % (or `null`) |
| `stock_status` | `IN_STOCK`, `OUT_OF_STOCK`, or `UNKNOWN` |
| `currency` | Always `INR` |
| `scraped_at` | UTC ISO-8601 timestamp |

## Configuration

All values live in `.env` (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `BRAND_NAME` | Dermatouch | Search query |
| `MAX_PAGES` | 5 | Max pagination depth |
| `HEADLESS` | True | Headless browser mode |
| `TIMEOUT` | 30000 | Element timeout (ms) |
| `NAVIGATION_TIMEOUT` | 60000 | Page load timeout (ms) |
| `RETRY_ATTEMPTS` | 3 | Navigation retry count |
| `RETRY_WAIT_SECONDS` | 2 | Base backoff seconds |
| `LOG_LEVEL` | INFO | Log verbosity |
| `ANTHROPIC_API_KEY` | — | Required for Phase 4. Anthropic API key |
| `CLAUDE_MODEL` | claude-sonnet-4-20250514 | Claude model |
| `NORMALIZATION_BATCH_SIZE` | 20 | Snapshots per Claude request |
| `BROWSER_TYPE` | firefox | Browser engine: `firefox` or `chromium`. Firefox recommended for Nykaa/Myntra |
| `SMTP_HOST` | smtp.gmail.com | Email SMTP server |
| `SMTP_PORT` | 465 | SMTP port (465=SSL, 587=STARTTLS) |
| `SMTP_USERNAME` | — | Gmail address for sending alerts |
| `SMTP_PASSWORD` | — | Gmail app password |
| `EMAIL_FROM` | — | Sender email address |
| `EMAIL_TO` | — | Comma-separated recipient addresses |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | — | Path to Google service account JSON credentials |
| `GOOGLE_SPREADSHEET_URL` | — | Full URL of the Google Sheets dashboard |
| `DATA_DIR` | data | Directory for generated data files |
| `LOG_DIR` | logs | Directory for log files |

## Docker

```bash
# Build and run
docker compose up --build

# Run in background
docker compose up -d

# View logs
docker compose logs -f pricetracker

# Stop
docker compose down
```

The Docker image uses Firefox by default (`BROWSER_TYPE=firefox`) for Nykaa/Myntra compatibility.

## Project layout

```
PriceTracker/
├── config/
│   └── settings.py
├── data/
│   ├── amazon_products.csv          (generated)
│   ├── amazon_products.json         (generated)
│   ├── amazon_snapshots.csv         (generated)
│   ├── amazon_snapshots.json        (generated)
│   ├── flipkart_products.csv        (generated)
│   ├── flipkart_products.json       (generated)
│   ├── flipkart_snapshots.csv       (generated)
│   ├── flipkart_snapshots.json      (generated)
│   ├── nykaa_products.csv           (generated)
│   ├── nykaa_snapshots.csv          (generated)
│   ├── myntra_products.csv          (generated)
│   ├── myntra_snapshots.csv         (generated)
│   ├── normalized_products.csv      (generated)
│   ├── normalized_products.json     (generated)
│   ├── change_events.csv            (generated)
│   ├── change_events.json           (generated)
│   └── pricetracker.db              (generated)
├── logs/
│   ├── discovery.log                (generated)
│   └── full_pipeline.log            (generated)
├── n8n/
│   └── pricetracker_workflow.json
├── src/
│   ├── marketplace/
│   │   ├── __init__.py
│   │   ├── marketplace_enum.py
│   │   ├── base_discovery.py
│   │   ├── base_scraper.py
│   │   └── marketplace_factory.py
│   ├── discovery/
│   │   ├── amazon_discovery.py
│   │   ├── flipkart_discovery.py
│   │   ├── nykaa_discovery.py
│   │   ├── myntra_discovery.py
│   │   ├── jiomart_discovery.py       (stub)
│   │   ├── blinkit_discovery.py       (stub)
│   │   ├── zepto_discovery.py         (stub)
│   │   ├── firstcry_discovery.py      (stub)
│   │   └── flipkart_minutes_discovery.py (stub)
│   ├── models/
│   │   ├── product.py
│   │   ├── product_snapshot.py
│   │   ├── normalized_product.py
│   │   ├── pipeline_run.py
│   │   └── change_event.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── schemas.py
│   │   ├── claude_client.py
│   │   ├── prompt_builder.py
│   │   ├── response_validator.py
│   │   └── normalizer.py
│   ├── parsers/
│   │   ├── amazon_product_parser.py
│   │   ├── flipkart_product_parser.py
│   │   ├── nykaa_product_parser.py
│   │   ├── myntra_product_parser.py
│   │   ├── jiomart_product_parser.py    (stub)
│   │   ├── blinkit_product_parser.py    (stub)
│   │   ├── zepto_product_parser.py      (stub)
│   │   ├── firstcry_product_parser.py   (stub)
│   │   └── flipkart_minutes_product_parser.py (stub)
│   ├── scrapers/
│   │   ├── amazon_scraper.py
│   │   ├── flipkart_scraper.py
│   │   ├── nykaa_scraper.py
│   │   ├── myntra_scraper.py
│   │   ├── jiomart_scraper.py          (stub)
│   │   ├── blinkit_scraper.py          (stub)
│   │   ├── zepto_scraper.py            (stub)
│   │   ├── firstcry_scraper.py         (stub)
│   │   └── flipkart_minutes_scraper.py (stub)
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── normalization_pipeline.py
│   │   ├── comparison_pipeline.py
│   │   ├── sheets_pipeline.py
│   │   ├── email_pipeline.py
│   │   └── full_pipeline.py
│   ├── services/
│   │   ├── snapshot_exporter.py
│   │   ├── normalized_exporter.py
│   │   ├── change_event_exporter.py
│   │   ├── baseline_manager.py
│   │   ├── comparison_engine.py
│   │   └── change_detector.py
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── sqlite_client.py
│   │   ├── migrations.py
│   │   └── repositories/
│   │       ├── __init__.py
│   │       ├── pipeline_run_repository.py
│   │       ├── normalized_product_repository.py
│   │       ├── snapshot_repository.py
│   │       └── change_event_repository.py
│   ├── sheets/
│   │   ├── google_auth.py
│   │   ├── sheets_client.py
│   │   ├── sheets_exporter.py
│   │   └── formatter.py
│   ├── email/
│   │   ├── email_models.py
│   │   ├── email_builder.py
│   │   ├── html_renderer.py
│   │   ├── email_sender.py
│   │   ├── template_engine.py
│   │   ├── subject_generator.py
│   │   └── assets/
│   │       └── base_template.html
│   └── utils/
│       ├── browser.py
│       ├── file_handler.py
│       ├── logger.py
│       ├── navigation.py
│       ├── price_parser.py
│       └── stock_classifier.py
├── tests/
│   ├── test_amazon_parser.py
│   ├── test_base_classes.py
│   ├── test_deduplication.py
│   ├── test_flipkart_parser.py
│   ├── test_marketplace_factory.py
│   ├── test_marketplace_factory_phase9.py
│   ├── test_nykaa_parser.py
│   ├── test_myntra_parser.py
│   ├── test_normalizer.py
│   ├── test_prompt_builder.py
│   ├── test_response_validator.py
│   ├── test_schemas.py
│   ├── test_models_phase5.py
│   ├── test_storage.py
│   ├── test_comparison.py
│   ├── test_comparison_pipeline.py
│   ├── test_shared_utils.py
│   ├── test_full_pipeline.py
│   └── test_settings_phase9.py
├── main.py                         (Phase 1 entry point)
├── scrape.py                       (Phase 2 entry point)
├── run_marketplace.py              (Phase 3 unified CLI)
├── run_pipeline.py                 (Phase 8 full pipeline CLI)
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── Makefile
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .env
├── .env.example
├── .gitignore
└── README.md
```

## Phase 4 — Claude-Powered Product Normalization

Cross-marketplace product matching using Claude. Groups listings that refer to the same physical product and extracts canonical attributes.

### Architecture

```
ProductSnapshots (from Phase 2/3)
      │
      ▼
NormalizationPipeline ──────────────────────────────────────────┐
      │                                                         │
      ├── ProductNormalizer                                     │
      │       │                                                 │
      │       ├── Split into batches (configurable)             │
      │       │                                                 │
      │       ├── PromptBuilder → system/user prompts           │
      │       │                                                 │
      │       ├── ClaudeClient.chat_json() → raw JSON           │
      │       │                                                 │
      │       ├── ResponseValidator → validated Pydantic        │
      │       │                                                 │
      │       └── Map to NormalizedProduct domain models        │
      │                                                         │
      └── NormalizedExporter → CSV/JSON                         │
                                                                  │
      NormalizedProduct records ─────────────────────────────────┘
```

### Key files

| Module | Responsibility |
|--------|---------------|
| `src/models/normalized_product.py` | `NormalizedProduct` + `MarketplaceRef` domain models |
| `src/ai/__init__.py` | AI package exports |
| `src/ai/schemas.py` | Claude request/response Pydantic schemas |
| `src/ai/claude_client.py` | Anthropic API wrapper (auth, retry, timeout) |
| `src/ai/prompt_builder.py` | All LLM prompts (normalization, brand validation, alerts) |
| `src/ai/response_validator.py` | Pydantic validation of Claude JSON output |
| `src/ai/normalizer.py` | Core normalization: batch → Claude → NormalizedProduct |
| `src/pipeline/__init__.py` | Pipeline package |
| `src/pipeline/normalization_pipeline.py` | Reusable pipeline (CLI, n8n, tests) |
| `src/services/normalized_exporter.py` | CSV/JSON export for normalized products |

### Usage

```bash
# Set your Anthropic API key in .env
ANTHROPIC_API_KEY=sk-ant-...

# Run normalization programmatically
from src.ai import ClaudeClient, ProductNormalizer
from src.pipeline import NormalizationPipeline

client = ClaudeClient(api_key="your-key")
pipeline = NormalizationPipeline(client, batch_size=20)
normalized = pipeline.run(snapshots, brand="Dermatouch")
```

### Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | Required. Anthropic API key |
| `CLAUDE_MODEL` | `claude-sonnet-4-20250514` | Claude model identifier |
| `CLAUDE_MAX_TOKENS` | 8192 | Max response tokens |
| `CLAUDE_TIMEOUT_SECONDS` | 120 | API request timeout |
| `CLAUDE_MAX_RETRIES` | 2 | Retry attempts on transient errors |
| `NORMALIZATION_BATCH_SIZE` | 20 | Snapshots per Claude request |
| `DATABASE_FILENAME` | pricetracker.db | SQLite database filename |
| `PRICE_CHANGE_THRESHOLD` | 10.0 | Min % change for price events |
| `MARKETPLACE_GAP_THRESHOLD` | 15.0 | Min % gap for marketplace gap events |

### Output columns

| Column | Description |
|--------|-------------|
| `sku` | Auto-generated canonical SKU |
| `canonical_name` | Standardized product name |
| `brand` | Extracted brand name |
| `size` | Product size/volume (e.g. `100ml`) |
| `variant` | Product variant (e.g. `SPF 50`) |
| `category` | Product category (e.g. `Sunscreen`) |
| `marketplaces` | Comma-separated marketplace names |
| `product_ids` | Comma-separated marketplace IDs |
| `product_urls` | Pipe-separated product URLs |
| `prices` | Comma-separated prices |
| `in_stock` | Comma-separated Yes/No |
| `confidence` | Normalization confidence (0.0–1.0) |
| `normalized_at` | UTC ISO-8601 timestamp |

## Phase 5 — Historical Storage & Change Detection

Persists every normalized product snapshot into SQLite, compares with the previous run, and generates structured business events.

### Architecture

```
NormalizedProducts (from Phase 4)
      │
      ▼
ComparisonPipeline ─────────────────────────────────────────────┐
      │                                                         │
      ├── SQLiteClient → run_migrations()                       │
      │                                                         │
      ├── PipelineRunRepository → create/update run             │
      │                                                         │
      ├── NormalizedProductRepository → persist products         │
      │                                                         │
      ├── SnapshotRepository → persist marketplace refs          │
      │                                                         │
      ├── BaselineManager → first run? (no events)              │
      │                                                         │
      ├── ComparisonEngine → raw diffs (no thresholds)          │
      │                                                         │
      ├── ChangeDetector → business rules → ChangeEvents        │
      │                                                         │
      ├── ChangeEventRepository → persist events                │
      │                                                         │
      └── ChangeEventExporter → CSV/JSON                        │
                                                                  │
      list[ChangeEvent] ─────────────────────────────────────────┘
```

### Key files

| Module | Responsibility |
|--------|---------------|
| `src/models/pipeline_run.py` | `PipelineRun` + `RunStatus` domain models |
| `src/models/change_event.py` | `ChangeEvent` + `EventType` + `Severity` models |
| `src/storage/sqlite_client.py` | SQLite connection, transactions, graceful shutdown |
| `src/storage/migrations.py` | Automatic schema creation and versioned migrations |
| `src/storage/repositories/` | SQL-only CRUD (one repository per table) |
| `src/services/baseline_manager.py` | First-run detection (no events on baseline) |
| `src/services/comparison_engine.py` | Pure math — raw differences, no thresholds |
| `src/services/change_detector.py` | Business rules → typed ChangeEvents with severity |
| `src/services/change_event_exporter.py` | CSV/JSON export for change events |
| `src/pipeline/comparison_pipeline.py` | End-to-end pipeline (CLI, n8n, tests) |

### Usage

```python
from src.pipeline import ComparisonPipeline
from src.services.change_detector import ChangeDetectorConfig

config = ChangeDetectorConfig(
    price_change_threshold=10.0,
    marketplace_gap_threshold=15.0,
)

pipeline = ComparisonPipeline(
    db_path="data/pricetracker.db",
    config=config,
)

events = pipeline.run(
    normalized_products,
    csv_path=Path("data/change_events.csv"),
    json_path=Path("data/change_events.json"),
)
```

### Event types

| Event | Description | Default Severity |
|-------|-------------|-----------------|
| `PRICE_DROP` | Price decreased ≥ threshold | LOW → CRITICAL |
| `PRICE_INCREASE` | Price increased ≥ threshold | LOW → CRITICAL |
| `OUT_OF_STOCK` | Product went out of stock | CRITICAL |
| `BACK_IN_STOCK` | Product came back in stock | MEDIUM |
| `NEW_PRODUCT` | New product not in previous run | LOW |
| `REMOVED_PRODUCT` | Product missing from current run | HIGH |
| `BEST_PRICE_CHANGED` | Best cross-marketplace price changed | MEDIUM |
| `MARKETPLACE_PRICE_GAP` | Price gap ≥ threshold across marketplaces | LOW → CRITICAL |

### Severity classification

| Level | Threshold |
|-------|-----------|
| LOW | ≤ 5% |
| MEDIUM | ≤ 15% |
| HIGH | ≤ 25% |
| CRITICAL | > 25% or stock transition |

### Database schema

SQLite at `data/pricetracker.db` with tables:
- `pipeline_runs` — Execution metadata (timing, counts, git commit, Claude model)
- `normalized_products` — Canonical product records per run
- `product_snapshots` — Per-marketplace listing data per run
- `change_events` — Detected business events per run

### Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_FILENAME` | `pricetracker.db` | SQLite database filename |
| `PRICE_CHANGE_THRESHOLD` | 10.0 | Minimum % change to generate price events |
| `MARKETPLACE_GAP_THRESHOLD` | 15.0 | Minimum % gap for marketplace gap events |

## Phase 9 — Marketplace Expansion Framework

Expands the marketplace framework to support 9 marketplaces using a plugin architecture.

### Supported Marketplaces

| Marketplace | Status | Type |
|-------------|--------|------|
| Amazon | Fully implemented | Full search + scrape |
| Flipkart | Fully implemented | Full search + scrape |
| Nykaa | Fully implemented | Full search + scrape |
| Myntra | Fully implemented | Full search + scrape |
| JioMart | Stub (framework ready) | Discovery + scraper raise `NotImplementedError` |
| Blinkit | Stub (framework ready) | Quick-commerce; category-based discovery needed |
| Zepto | Stub (framework ready) | Quick-commerce; category-based discovery needed |
| FirstCry | Stub (framework ready) | Kids/baby products |
| Flipkart Minutes | Stub (framework ready) | Flipkart quick-commerce arm |

### Architecture

```
MarketplaceFactory
        │
        ├── Amazon        (fully implemented)
        ├── Flipkart      (fully implemented)
        ├── Nykaa         (fully implemented)
        ├── Myntra        (fully implemented)
        ├── JioMart       (stub — NotImplementedError)
        ├── Blinkit       (stub — quick-commerce)
        ├── Zepto         (stub — quick-commerce)
        ├── FirstCry      (stub)
        └── FlipkartMinutes (stub — Flipkart arm)
                │
                ▼
        Discovery Engine  (BaseDiscoveryEngine)
                │
                ▼
            Scraper       (BaseMarketplaceScraper)
                │
                ▼
             Parser       (DOM-only, no navigation)
                │
                ▼
       ProductSnapshot
                │
                ▼
      Claude Normalization
                │
                ▼
       Historical Database
                │
                ▼
        Google Sheets
                │
                ▼
         Email Alerts
                │
                ▼
              n8n
```

### Adding a new marketplace

1. Add enum value to `src/marketplace/marketplace_enum.py`
2. Create `src/parsers/{marketplace}_product_parser.py` — DOM extraction only
3. Create `src/discovery/{marketplace}_discovery.py` — extends `BaseDiscoveryEngine`
4. Create `src/scrapers/{marketplace}_scraper.py` — extends `BaseMarketplaceScraper`
5. Register in `src/marketplace/marketplace_factory.py` (add 2 `if` branches)
6. Add settings to `config/settings.py` (base URL, search path, filenames)
7. Add env vars to `.env`
8. Update `src/pipeline/full_pipeline.py` path helpers if needed

**No changes to pipelines, storage, normalization, Sheets, email, or n8n.**

### Parser pattern

Each parser is a plain class (no ABC) with:
```python
class NewMarketplaceProductParser:
    def parse(self, page: Page, product: Product) -> ProductSnapshot:
        self._guard_page(page)
        selling_price = self._extract_price(page)
        mrp = self._extract_mrp(page)
        discount = _compute_discount(selling_price, mrp)
        stock = self._extract_stock_status(page)
        return ProductSnapshot(...)
```

Price extraction priority:
1. JSON-LD structured data (most stable)
2. Marketplace-specific CSS selectors (multiple variants)
3. Fallback selectors

### Anti-bot considerations

- All marketplaces use Playwright with anti-automation flags
- `BrowserManager` disables `AutomationControlled` blink feature
- User agent, viewport, locale, and geolocation configured per run
- `navigate_with_retry()` with exponential backoff (Tenacity)
- Quick-commerce platforms (Blinkit, Zepto) may need additional handling:
  - SPA hydration waits
  - Category-based navigation (not search-based)
  - Aggressive rate limiting

### Quick-commerce notes

Blinkit and Zepto are quick-commerce (10-minute delivery) platforms. Their catalogs are:
- **Category-based**, not search-based
- **SPA-heavy**, requiring longer JS hydration waits
- **Location-dependent** — product availability varies by delivery pincode
- May require **different discovery strategies** than traditional search-based scrapers

## Phase 6 — Google Sheets Dashboard

Exports normalized products and change events to a Google Sheets spreadsheet. Sheets is a **view** layer — all historical data is persisted in SQLite first.

| Module | Responsibility |
|--------|---------------|
| `src/sheets/google_auth.py` | Service account authentication |
| `src/sheets/sheets_client.py` | gspread wrapper (read/write/format) |
| `src/sheets/formatter.py` | Conditional formatting rules |
| `src/sheets/sheets_exporter.py` | Export orchestration |
| `src/pipeline/sheets_pipeline.py` | Reusable pipeline |

## Phase 7 — Professional HTML Email

Generates responsive HTML email alerts with price change summaries, top discounts, and marketplace gap analysis.

| Module | Responsibility |
|--------|---------------|
| `src/email/email_models.py` | `EmailConfig`, `EmailPayload` (frozen dataclasses) |
| `src/email/template_engine.py` | Jinja2 template rendering |
| `src/email/html_renderer.py` | Inline CSS, table-based layout |
| `src/email/email_builder.py` | Builds `EmailPayload` from change events |
| `src/email/email_sender.py` | SMTP send with retry (Tenacity) |
| `src/email/subject_generator.py` | Dynamic subject lines |
| `src/email/assets/base_template.html` | Jinja2 base email template |
| `src/pipeline/email_pipeline.py` | Reusable pipeline |

## Phase 10 — Production Hardening

Observability, performance, reliability, and deployment infrastructure.

| Module | Responsibility |
|--------|---------------|
| `src/observability/metrics.py` | Metrics collection |
| `src/observability/performance.py` | Performance monitoring |
| `src/observability/health_check.py` | Health check endpoints |
| `src/observability/performance_report.py` | Performance reporting |
| `src/reliability/rate_limiter.py` | Token-bucket rate limiting per marketplace |
| `src/reliability/circuit_breaker.py` | Circuit breaker pattern |
| `src/reliability/graceful_shutdown.py` | Signal handling, cleanup |
| `src/security/secret_masker.py` | Log-time secret masking |
| `src/security/config_validator.py` | Startup config validation |
| `src/monitoring/session_manager.py` | Session lifecycle |
| `src/utils/logger.py` | JSON logs (file) + colored text (console) |

## Configuration
