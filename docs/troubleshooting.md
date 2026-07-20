# Troubleshooting

## Browser Issues

### Playwright not installed
```
playwright._impl._errors.Error: playwright install chromium
```
**Fix**: `playwright install chromium --with-deps`

### Browser hangs on navigation
**Fix**: Increase timeouts in `.env`:
```
TIMEOUT=60000
NAVIGATION_TIMEOUT=120000
```

### Anti-bot detection (CAPTCHA)
**Symptoms**: Scraping returns empty results or 403 errors.
**Fix**: The browser already has anti-detection measures. If blocked:
1. Reduce `MAX_PAGES` to 1-2
2. Increase `RETRY_WAIT_SECONDS` to 5-10
3. Try running with `HEADLESS=False` to debug

## Claude API Issues

### Invalid API key
```
anthropic.AuthenticationError: Invalid API key
```
**Fix**: Set `ANTHROPIC_API_KEY` in `.env` to a valid key.

### Rate limiting
```
anthropic.RateLimitError: Too many requests
```
**Fix**: Reduce `NORMALIZATION_BATCH_SIZE` or increase `CLAUDE_TIMEOUT_SECONDS`.

### Timeout
```
anthropic.APITimeoutError: Request timed out
```
**Fix**: Increase `CLAUDE_TIMEOUT_SECONDS` in `.env`.

## Database Issues

### Database locked
```
sqlite3.OperationalError: database is locked
```
**Fix**: Close any other process using the DB. The pipeline uses WAL mode with 5s busy timeout.

### Schema mismatch after update
**Fix**: Delete `data/pricetracker.db` and re-run. Migrations run automatically.

## Email Issues

### SMTP authentication failed
**Fix**: For Gmail, use an App Password (not your account password):
1. Enable 2FA on Google account
2. Generate App Password at https://myaccount.google.com/apppasswords
3. Set `SMTP_PASSWORD` to the App Password

### Email not sending
**Check**: Run health check to verify SMTP config:
```bash
python -m src.monitoring.health_check
```

## Google Sheets Issues

### Credentials not found
```
google.auth.exceptions.GoogleAuthError
```
**Fix**: Place `credentials.json` (service account key) in the project root.

### Permission denied
**Fix**: Share the Google Sheet with the service account email from `credentials.json`.

## Docker Issues

### Build fails
**Fix**: Ensure Docker Desktop is running and you have sufficient disk space.

### Container exits immediately
**Fix**: Check logs: `docker compose logs pricetracker`

### Volume permissions
**Fix**: On Linux, ensure the `data/` directory is writable by the container user.

## Performance Issues

### Slow scraping
**Check**: Review `reports/performance_report.html` for per-marketplace timing.
**Fix**: Increase `RETRY_ATTEMPTS` or adjust rate limiter settings.

### High memory usage
**Check**: RSS is reported in health checks and performance reports.
**Fix**: Reduce `MAX_PAGES` or `NORMALIZATION_BATCH_SIZE`.

## Quick Diagnostics

```bash
# 1. Check configuration
python -m src.monitoring.health_check

# 2. Run tests
python -m pytest tests/ -v --tb=short

# 3. Check logs
tail -50 logs/discovery.log

# 4. Generate performance report
python -c "from src.monitoring.performance_report import generate_report; generate_report()"
```
