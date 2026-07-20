# Architecture

## System Overview

PriceTracker is a multi-marketplace product price tracker with AI-powered normalization, historical comparison, and automated notifications.

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Pipeline Orchestrator                         │
│                     (FullPipeline / run_pipeline.py)                  │
├──────────┬──────────┬──────────┬──────────┬──────────┬──────────────┤
│ Phase 1  │ Phase 2  │ Phase 3  │ Phase 4  │ Phase 5  │   Phase 6    │
│ Discovery│ Scraping │Normalizat│ Compare  │  Sheets  │    Email     │
│          │          │  ion     │          │          │              │
│ Playwright│Playwright│  Claude  │  SQLite  │ gspread  │  Jinja2+SMTP│
└────┬─────┴────┬─────┴────┬─────┴────┬─────┴────┬─────┴──────┬──────┘
     │          │          │          │          │            │
     ▼          ▼          ▼          ▼          ▼            ▼
  Catalog    Snapshots  Normalized  Change    Dashboard    Email
   CSV        CSV/JSON   CSV/JSON   Events    (Google)    Digest
```

## Data Flow

```
Brand Name ("Dermatouch")
       │
       ▼
MarketplaceFactory ─── creates ───> DiscoveryEngine
       │                                │
       │                          Search + Paginate
       │                                │
       │                          Product Catalog (CSV/JSON)
       │                                │
       │                          MarketplaceFactory
       │                                │
       │                          BaseMarketplaceScraper
       │                                │
       │                          ProductSnapshot (per listing)
       │                                │
       ▼                                ▼
  ProductNormalizer (Claude AI)
       │
       │  Groups listings across marketplaces
       │  Generates semantic SKUs
       │
       ▼
  NormalizedProduct
       │
       ├──> SQLite (historical storage)
       │         │
       │         ├──> BaselineManager (first run detection)
       │         ├──> ComparisonEngine (raw diffs)
       │         └──> ChangeDetector (business rules → ChangeEvents)
       │
       ├──> Google Sheets Dashboard
       │
       └──> Email Digest (HTML)
```

## ER Diagram

```
┌─────────────────────┐     ┌──────────────────────────┐
│    pipeline_runs     │     │    normalized_products    │
├─────────────────────┤     ├──────────────────────────┤
│ id (PK)             │──┐  │ id (PK)                  │
│ status              │  │  │ run_id (FK)              │
│ started_at          │  ├──│ sku                      │
│ completed_at        │  │  │ canonical_name           │
│ duration_seconds    │  │  │ brand                    │
│ normalized_products │  │  │ size                     │
│ change_events       │  │  │ variant                  │
│ git_commit          │  │  │ category                 │
│ claude_model        │  │  │ confidence               │
└─────────────────────┘  │  │ normalized_at            │
                         │  └──────────────────────────┘
                         │
                         │  ┌──────────────────────────┐
                         │  │    product_snapshots      │
                         │  ├──────────────────────────┤
                         ├──│ id (PK)                  │
                         │  │ normalized_product_id(FK)│
                         │  │ marketplace              │
                         │  │ product_id               │
                         │  │ product_name             │
                         │  │ product_url              │
                         │  │ selling_price            │
                         │  │ mrp                      │
                         │  │ discount_percent         │
                         │  │ stock_status             │
                         │  │ currency                 │
                         │  │ scraped_at               │
                         │  └──────────────────────────┘
                         │
                         │  ┌──────────────────────────┐
                         │  │     change_events         │
                         │  ├──────────────────────────┤
                         └──│ id (PK)                  │
                            │ run_id (FK)              │
                            │ event_type               │
                            │ severity                 │
                            │ sku                      │
                            │ product_name             │
                            │ marketplace              │
                            │ old_value                │
                            │ new_value                │
                            │ percent_change           │
                            │ detected_at              │
                            └──────────────────────────┘
```

## Clean Architecture Layers

| Layer | Modules | Responsibility |
|-------|---------|----------------|
| **Framework** | `marketplace_enum.py`, `base_discovery.py`, `base_scraper.py`, `marketplace_factory.py` | Plugin routing, ABCs |
| **Domain** | `product.py`, `product_snapshot.py`, `normalized_product.py`, `pipeline_run.py`, `change_event.py` | Data models, enums |
| **Use Case** | `discovery/*.py`, `scrapers/*.py`, `parsers/*.py` | Marketplace-specific logic |
| **Service** | `services/*.py`, `pipeline/*.py` | Business rules, orchestration |
| **AI** | `claude_client.py`, `prompt_builder.py`, `normalizer.py` | Claude API integration |
| **Storage** | `sqlite_client.py`, `repositories/*.py` | SQL-only persistence |
| **Monitoring** | `metrics.py`, `performance.py`, `health_check.py` | Observability |
| **Infrastructure** | `browser.py`, `file_handler.py`, `logger.py`, `rate_limiter.py`, `circuit_breaker.py` | External system adapters |
| **Config** | `settings.py`, `config_validator.py` | Environment-driven config |

## Design Principles

1. **Open/Closed**: Adding a marketplace requires zero changes to existing code
2. **Single Responsibility**: Each class has one reason to change
3. **Dependency Inversion**: Pipelines depend on ABCs, not concrete implementations
4. **Repository Pattern**: SQL only in repositories, no business logic in DB layer
5. **Fail-Fast**: Configuration validated at startup, circuits break on repeated failures
6. **Zero Global State**: Singletons are thread-safe with explicit reset for testing
