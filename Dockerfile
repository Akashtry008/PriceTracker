# ── Stage 1: Dependencies ──────────────────────────────────────
FROM python:3.12-slim AS deps

WORKDIR /app

# System deps for Playwright
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    ca-certificates \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libx11-xcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Stage 2: Playwright browser ────────────────────────────────
FROM deps AS playwright

RUN playwright install chromium
RUN playwright install-deps chromium

# ── Stage 3: Final image ───────────────────────────────────────
FROM playwright AS final

WORKDIR /app

# Copy application code
COPY config/ config/
COPY src/ src/
COPY data/ data/
COPY main.py scrape.py run_marketplace.py run_pipeline.py ./
COPY pyproject.toml .
COPY .env .env

# Create directories for runtime data
RUN mkdir -p data/sessions data/reports logs outputs

# Non-root user for security
RUN useradd --create-home --shell /bin/bash appuser
RUN chown -R appuser:appuser /app
USER appuser

# Health check
HEALTHCHECK --interval=60s --timeout=10s --retries=3 \
    CMD python -c "from src.monitoring.health_check import run_health_check_cli; run_health_check_cli()" || exit 1

# Default command
ENTRYPOINT ["python"]
CMD ["run_pipeline.py"]
