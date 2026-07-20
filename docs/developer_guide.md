# Developer Guide

## Setup

```bash
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
pip install -r requirements-dev.txt
playwright install chromium --with-deps
```

## Running Tests

```bash
# All tests
python -m pytest tests/ -v

# With coverage
python -m pytest tests/ -v --cov=src --cov-report=term-missing

# Specific test file
python -m pytest tests/test_amazon_parser.py -v

# Skip slow tests
python -m pytest tests/ -v -m "not slow"
```

## Code Quality

```bash
# Lint
ruff check src/ config/ tests/

# Auto-fix lint issues
ruff check --fix src/ config/ tests/

# Format
ruff format src/ config/ tests/

# Type check
mypy src/ --ignore-missing-imports

# All checks at once
make check
```

## Project Structure

```
src/
├── marketplace/      # Plugin framework (enum, ABCs, factory)
├── discovery/        # Per-marketplace search engines
├── scrapers/         # Per-marketplace page scrapers
├── parsers/          # Per-marketplace DOM extraction
├── models/           # Pydantic domain models
├── ai/               # Claude API integration
├── pipeline/         # Pipeline orchestration
├── services/         # Business logic services
├── storage/          # SQLite + repositories
├── sheets/           # Google Sheets export
├── email/            # Email notification
├── monitoring/       # Metrics, health checks, perf
└── utils/            # Shared utilities
```

## Adding a New Marketplace

1. Add enum to `src/marketplace/marketplace_enum.py`
2. Create `src/parsers/{name}_product_parser.py`
3. Create `src/discovery/{name}_discovery.py`
4. Create `src/scrapers/{name}_scraper.py`
5. Register in `src/marketplace/marketplace_factory.py`
6. Add settings to `config/settings.py`
7. Add env vars to `.env`
8. Update `src/pipeline/full_pipeline.py` path helpers

See [architecture.md](architecture.md) for details.

## Adding a New Pipeline Phase

1. Create `src/pipeline/{name}_pipeline.py`
2. Implement `run()` method
3. Add to `FullPipeline` in `full_pipeline.py`
4. Add CLI flag in `run_pipeline.py`
5. Write tests in `tests/test_{name}_pipeline.py`

## Commit Convention

```
<type>(<scope>): <description>

Types: feat, fix, docs, style, refactor, test, chore
Scopes: marketplace, pipeline, ai, storage, monitoring, utils
```

Examples:
- `feat(myntra): add Myntra discovery engine`
- `fix(pipeline): handle empty snapshots in normalization`
- `docs(architecture): add ER diagram`
