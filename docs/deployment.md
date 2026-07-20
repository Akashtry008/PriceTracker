# Deployment Guide

## Prerequisites

- Python 3.12+
- Playwright Chromium browser
- Anthropic API key (for normalization)
- Optional: Google Sheets credentials, SMTP for email

## Local Deployment

```bash
# 1. Clone and setup
git clone <repo-url>
cd PriceTracker
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # macOS/Linux

# 2. Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt  # for dev tools
playwright install chromium --with-deps

# 3. Configure
copy .env.example .env  # Windows
# cp .env.example .env  # macOS/Linux
# Edit .env with your settings

# 4. Run health check
python -m src.monitoring.health_check

# 5. Run pipeline
python run_pipeline.py --skip-browser  # use existing data
python run_pipeline.py                  # full with browser
```

## Docker Deployment

```bash
# Build and run (skip browser — uses existing data)
docker compose up --build pricetracker

# Build and run with browser automation
docker compose --profile full up --build pricetracker-browser

# Run health check
docker compose --profile ops run --rm healthcheck
```

### Docker volumes

| Host path | Container path | Purpose |
|-----------|---------------|---------|
| `./data` | `/app/data` | Product catalogs, snapshots, DB |
| `./logs` | `/app/logs` | Application logs |
| `./outputs` | `/app/outputs` | Email HTML outputs |
| `./sessions` | `/app/data/sessions` | Browser session persistence |

### Environment variables

All configuration is via environment variables (see `.env.example`). Docker Compose reads from `.env` automatically.

## CI/CD (GitHub Actions)

Pipeline runs on push to `main`/`develop` and on PRs:

```
Install → Lint (Ruff) → Format check → Type check (mypy)
  → Tests (pytest + coverage) → Security audit (pip-audit)
  → Docker build
```

### Required secrets

| Secret | Purpose |
|--------|---------|
| `ANTHROPIC_API_KEY` | Claude API for normalization (optional in CI) |

## Cron Scheduling (n8n)

```json
{
  "cronExpression": "0 6 * * *",
  "command": "python run_pipeline.py --json-only"
}
```

Runs daily at 6:00 AM IST. n8n workflow triggers the pipeline and sends failure emails.

## Health Monitoring

```bash
# Quick health check
python -m src.monitoring.health_check

# Output:
# [PASS] sqlite: Connected. 4 tables found.
# [PASS] disk_space: 45.2 GB free (32% used)
# [FAIL] claude_api: ANTHROPIC_API_KEY not configured.
# [PASS] smtp: SMTP configured: smtp.gmail.com:587
# [PASS] google_sheets: Credentials found: credentials.json
# [PASS] browser: Playwright Chromium launches successfully.
```

## Troubleshooting

See [troubleshooting.md](troubleshooting.md) for common issues.
