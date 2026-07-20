.PHONY: help install install-dev lint format typecheck test test-cov \
       build run run-full health check clean docker docker-full

# ── Default target ──────────────────────────────────────────────
help: ## Show this help
	@echo "PriceTracker — Available Commands"
	@echo "=================================="
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ── Setup ───────────────────────────────────────────────────────
install: ## Install production dependencies
	pip install -r requirements.txt
	playwright install chromium --with-deps

install-dev: ## Install all dependencies (prod + dev)
	pip install -r requirements.txt
	pip install -r requirements-dev.txt
	playwright install chromium --with-deps

# ── Code Quality ────────────────────────────────────────────────
lint: ## Run Ruff linter
	ruff check src/ config/ tests/

format: ## Auto-format with Ruff
	ruff format src/ config/ tests/
	ruff check --fix src/ config/ tests/

typecheck: ## Run mypy type checker
	mypy src/ --ignore-missing-imports

# ── Testing ─────────────────────────────────────────────────────
test: ## Run all tests
	python -m pytest tests/ -v

test-cov: ## Run tests with coverage report
	python -m pytest tests/ -v --cov=src --cov-report=term-missing --cov-report=html
	@echo "Coverage report: htmlcov/index.html"

test-fast: ## Run tests excluding slow markers
	python -m pytest tests/ -v -m "not slow"

# ── Build & Run ─────────────────────────────────────────────────
build: ## Install + lint + test (full CI check)
	pip install -r requirements.txt
	$(MAKE) lint
	$(MAKE) test

run: ## Run full pipeline (skip browser)
	python run_pipeline.py --skip-browser

run-full: ## Run full pipeline with browser
	python run_pipeline.py

health: ## Run health checks
	python -m src.monitoring.health_check

# ── Docker ──────────────────────────────────────────────────────
docker: ## Build and run with Docker (skip browser)
	docker compose up --build pricetracker

docker-full: ## Build and run with Docker (full browser)
	docker compose --profile full up --build pricetracker-browser

docker-health: ## Run health check in Docker
	docker compose --profile ops run --rm healthcheck

# ── Cleanup ─────────────────────────────────────────────────────
clean: ## Remove build artifacts and caches
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	rm -rf dist/ build/ *.egg-info/
	@echo "Cleaned."

check: lint typecheck test ## Run all checks (lint + typecheck + test)
