"""Tests for Phase 10 — Production Hardening components."""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.monitoring.metrics import MetricsCollector, PhaseMetric
from src.monitoring.performance import PerformanceTracker, PhaseTimer
from src.monitoring.health_check import CheckResult, HealthChecker
from src.utils.rate_limiter import RateLimiter, TokenBucket, _RateLimitExceeded
from src.utils.circuit_breaker import CircuitBreaker, CircuitState, CircuitOpenError
from src.utils.secret_masker import SecretMasker
from src.utils.config_validator import validate_config, ValidationError
from src.utils.graceful_shutdown import GracefulShutdown
from src.utils.session_manager import SessionManager


# ── Metrics ─────────────────────────────────────────────────────


class TestMetricsCollector:
    """Tests for MetricsCollector singleton."""

    def setup_method(self) -> None:
        MetricsCollector.reset_singleton()

    def teardown_method(self) -> None:
        MetricsCollector.reset_singleton()

    def test_singleton_behavior(self) -> None:
        a = MetricsCollector()
        b = MetricsCollector()
        assert a is b

    def test_start_and_end_run(self) -> None:
        m = MetricsCollector()
        m.start_run("test-run-001")
        assert m.run_id == "test-run-001"
        assert m.start_time > 0
        time.sleep(0.01)
        m.end_run()
        assert m.end_time > m.start_time

    def test_phase_tracking(self) -> None:
        m = MetricsCollector()
        m.start_run("r1")
        idx = m.start_phase("discovery", marketplace="Amazon")
        time.sleep(0.01)
        m.end_phase(idx, status="success", products_count=10)
        assert len(m.phases) == 1
        assert m.phases[0].name == "discovery"
        assert m.phases[0].marketplace == "Amazon"
        assert m.phases[0].status == "success"
        assert m.phases[0].products_count == 10
        assert m.phases[0].duration_ms > 0

    def test_track_phase_context_manager(self) -> None:
        m = MetricsCollector()
        m.start_run("r2")
        with m.track_phase("scraping", marketplace="Flipkart"):
            time.sleep(0.01)
        assert len(m.phases) == 1
        assert m.phases[0].status == "success"

    def test_track_phase_on_exception(self) -> None:
        m = MetricsCollector()
        m.start_run("r3")
        with pytest.raises(ValueError):
            with m.track_phase("failing"):
                raise ValueError("test error")
        assert m.phases[0].status == "failure"
        assert m.phases[0].errors_count == 1

    def test_record_products(self) -> None:
        m = MetricsCollector()
        m.start_run("r4")
        m.record_products("discovered", 50)
        m.record_products("scraped", 45)
        m.record_products("normalized", 30)
        assert m.total_products_discovered == 50
        assert m.total_products_scraped == 45
        assert m.total_normalized == 30

    def test_products_per_minute(self) -> None:
        m = MetricsCollector()
        m.start_run("r5")
        m.record_products("scraped", 60)
        m.end_run()
        ppm = m.products_per_minute
        assert ppm > 0

    def test_export_json(self, tmp_path: Path) -> None:
        m = MetricsCollector()
        m.start_run("r6")
        m.record_products("scraped", 10)
        m.end_run()
        out = tmp_path / "metrics.json"
        m.export_json(out)
        data = json.loads(out.read_text())
        assert data["run_id"] == "r6"
        assert data["total_products_scraped"] == 10

    def test_to_dict(self) -> None:
        m = MetricsCollector()
        m.start_run("r7")
        m.end_run()
        d = m.to_dict()
        assert "run_id" in d
        assert "phases" in d
        assert "duration_seconds" in d

    def test_reset(self) -> None:
        m = MetricsCollector()
        m.start_run("r8")
        m.record_products("scraped", 10)
        m.reset()
        assert m.total_products_scraped == 0
        assert m.run_id == ""

    def test_phase_metric_to_dict(self) -> None:
        p = PhaseMetric(name="test", marketplace="Amazon", duration_ms=100.5, status="success")
        d = p.to_dict()
        assert d["name"] == "test"
        assert d["marketplace"] == "Amazon"
        assert d["duration_ms"] == 100.5


# ── Performance Tracker ─────────────────────────────────────────


class TestPerformanceTracker:
    """Tests for PerformanceTracker singleton."""

    def setup_method(self) -> None:
        PerformanceTracker.reset_singleton()

    def teardown_method(self) -> None:
        PerformanceTracker.reset_singleton()

    def test_singleton_behavior(self) -> None:
        a = PerformanceTracker()
        b = PerformanceTracker()
        assert a is b

    def test_record_timing(self) -> None:
        p = PerformanceTracker()
        p.record("scrape_amazon", 1500.0)
        p.record("scrape_amazon", 2000.0)
        samples = p.get_samples("scrape_amazon")
        assert len(samples) == 2
        assert samples[0].duration_ms == 1500.0

    def test_start_stop(self) -> None:
        p = PerformanceTracker()
        p.start("operation_1")
        time.sleep(0.01)
        duration = p.stop("operation_1")
        assert duration > 0

    def test_stop_nonexistent(self) -> None:
        p = PerformanceTracker()
        result = p.stop("nonexistent")
        assert result == 0.0

    def test_summary(self) -> None:
        p = PerformanceTracker()
        for ms in [100, 200, 300, 400, 500]:
            p.record("test_op", float(ms))
        summary = p.summary()
        assert "test_op" in summary
        assert summary["test_op"]["count"] == 5
        assert summary["test_op"]["mean_ms"] == 300.0
        assert summary["test_op"]["min_ms"] == 100.0
        assert summary["test_op"]["max_ms"] == 500.0

    def test_export_json(self, tmp_path: Path) -> None:
        p = PerformanceTracker()
        p.record("op1", 100.0)
        out = tmp_path / "perf.json"
        p.export_json(out)
        data = json.loads(out.read_text())
        assert "summary" in data
        assert "samples" in data

    def test_phase_timer_context_manager(self) -> None:
        p = PerformanceTracker()
        with PhaseTimer(p, "timed_op"):
            time.sleep(0.01)
        summary = p.summary()
        assert "timed_op" in summary
        assert summary["timed_op"]["mean_ms"] > 0


# ── Health Check ────────────────────────────────────────────────


class TestHealthCheck:
    """Tests for HealthChecker."""

    def _make_settings(self) -> MagicMock:
        settings = MagicMock()
        settings.database_path = Path(":memory:")
        settings.anthropic_api_key = ""
        settings.claude_model = "claude-sonnet-4-20250514"
        settings.smtp_host = "smtp.gmail.com"
        settings.smtp_port = 587
        settings.smtp_username = ""
        settings.smtp_password = ""
        settings.email_enabled = True
        settings.google_credentials_filename = "credentials.json"
        settings.data_dir = Path("/tmp/test_data")
        return settings

    def test_check_result_to_dict(self) -> None:
        r = CheckResult(name="test", healthy=True, message="OK", duration_ms=10.0)
        d = r.to_dict()
        assert d["name"] == "test"
        assert d["healthy"] is True

    def test_claude_api_not_configured(self) -> None:
        settings = self._make_settings()
        checker = HealthChecker(settings)
        result = checker.check_claude_api_config()
        assert result.healthy is False
        assert "not configured" in result.message.lower()

    def test_claude_api_configured(self) -> None:
        settings = self._make_settings()
        settings.anthropic_api_key = "sk-ant-api03-realkey123"
        checker = HealthChecker(settings)
        result = checker.check_claude_api_config()
        assert result.healthy is True

    def test_smtp_not_configured(self) -> None:
        settings = self._make_settings()
        checker = HealthChecker(settings)
        result = checker.check_smtp_config()
        assert result.healthy is False

    def test_smtp_configured(self) -> None:
        settings = self._make_settings()
        settings.smtp_username = "user@gmail.com"
        settings.smtp_password = "app-password"
        checker = HealthChecker(settings)
        result = checker.check_smtp_config()
        assert result.healthy is True

    def test_check_all_returns_report(self) -> None:
        settings = self._make_settings()
        checker = HealthChecker(settings)
        report = checker.check_all()
        assert "healthy" in report
        assert "checks" in report
        assert "failures" in report
        assert isinstance(report["checks"], list)


# ── Rate Limiter ────────────────────────────────────────────────


class TestRateLimiter:
    """Tests for RateLimiter."""

    def test_acquire_within_limit(self) -> None:
        limiter = RateLimiter(default_rpm=60)
        wait = limiter.acquire("test_marketplace", blocking=False)
        # Should not raise
        assert wait >= 0

    def test_context_manager(self) -> None:
        limiter = RateLimiter(default_rpm=60)
        with limiter.limit("amazon"):
            pass  # Should not block

    def test_marketplace_isolation(self) -> None:
        limiter = RateLimiter(default_rpm=60, marketplaces={"nykaa": 30})
        status = limiter.status()
        assert "nykaa" in status
        assert status["nykaa"]["max_tokens"] == 30.0

    def test_backoff_tracking(self) -> None:
        limiter = RateLimiter(default_rpm=60)
        limiter.record_success("amazon")
        limiter.wait_for_backoff("amazon")  # No failures, no wait

    def test_status(self) -> None:
        limiter = RateLimiter(default_rpm=60, marketplaces={"flipkart": 45})
        status = limiter.status()
        assert "flipkart" in status


class TestTokenBucket:
    """Tests for TokenBucket."""

    def test_acquire_tokens(self) -> None:
        bucket = TokenBucket(max_tokens=10, refill_rate=100)
        wait = bucket.acquire(1.0, blocking=False)
        assert wait == 0.0

    def test_available_tokens(self) -> None:
        bucket = TokenBucket(max_tokens=5, refill_rate=100)
        assert bucket.available_tokens == pytest.approx(5.0, abs=0.01)
        bucket.acquire(2.0, blocking=False)
        assert bucket.available_tokens == pytest.approx(3.0, abs=0.01)


# ── Circuit Breaker ─────────────────────────────────────────────


class TestCircuitBreaker:
    """Tests for CircuitBreaker."""

    def test_initial_state_closed(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        assert cb.allow_request("amazon") is True
        assert cb.get_state("amazon") == CircuitState.CLOSED

    def test_opens_after_threshold(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure("amazon")
        assert cb.get_state("amazon") == CircuitState.OPEN
        assert cb.allow_request("amazon") is False

    def test_half_open_after_cooldown(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=0.01)
        cb.record_failure("amazon")
        cb.record_failure("amazon")
        assert cb.get_state("amazon") == CircuitState.OPEN
        time.sleep(0.02)
        assert cb.allow_request("amazon") is True
        assert cb.get_state("amazon") == CircuitState.HALF_OPEN

    def test_close_after_success_in_half_open(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=0.01, half_open_max=1)
        cb.record_failure("amazon")
        cb.record_failure("amazon")
        time.sleep(0.02)
        cb.allow_request("amazon")  # transitions to HALF_OPEN
        cb.record_success("amazon")
        assert cb.get_state("amazon") == CircuitState.CLOSED

    def test_reopen_on_failure_in_half_open(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=0.01)
        cb.record_failure("amazon")
        cb.record_failure("amazon")
        time.sleep(0.02)
        cb.allow_request("amazon")
        cb.record_failure("amazon")
        assert cb.get_state("amazon") == CircuitState.OPEN

    def test_reset(self) -> None:
        cb = CircuitBreaker(failure_threshold=2)
        cb.record_failure("amazon")
        cb.record_failure("amazon")
        cb.reset("amazon")
        assert cb.get_state("amazon") == CircuitState.CLOSED

    def test_status(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        cb.record_failure("amazon")
        status = cb.status()
        assert "amazon" in status


# ── Secret Masker ───────────────────────────────────────────────


class TestSecretMasker:
    """Tests for SecretMasker."""

    def test_mask_anthropic_key(self) -> None:
        masker = SecretMasker()
        text = "key=sk-ant-api03-abc123def456"
        masked = masker.mask(text)
        assert "abc123def456" not in masked
        assert "REDACTED" in masked

    def test_mask_password(self) -> None:
        masker = SecretMasker()
        text = "password=mysecretvalue123"
        masked = masker.mask(text)
        assert "mysecretvalue123" not in masked

    def test_mask_known_secret(self) -> None:
        masker = SecretMasker()
        masker.add_secret("super-secret-key-12345")
        text = "token=super-secret-key-12345 here"
        masked = masker.mask(text)
        assert "super-secret-key-12345" not in masked

    def test_mask_dict(self) -> None:
        masker = SecretMasker()
        data = {"api_key": "sk-ant-api03-abc123", "brand": "Dermatouch"}
        masked = masker.mask_dict(data)
        assert "abc123" not in masked["api_key"]
        assert masked["brand"] == "Dermatouch"

    def test_no_false_positives(self) -> None:
        masker = SecretMasker()
        text = "Brand name is Dermatouch, price is 499"
        masked = masker.mask(text)
        assert masked == text

    def test_mask_bearer_token(self) -> None:
        masker = SecretMasker()
        text = "Authorization: Bearer abcdefghijklmnopqrstuvwxyz"
        masked = masker.mask(text)
        assert "abcdefghijklmnopqrstuvwxyz" not in masked

    def test_mask_short_secret_not_masked(self) -> None:
        masker = SecretMasker()
        masker.add_secret("abc")
        text = "val=abc"
        masked = masker.mask(text)
        assert masked == text  # Too short to mask


# ── Config Validator ────────────────────────────────────────────


class TestConfigValidator:
    """Tests for configuration validation."""

    def _make_settings(self, **overrides: object) -> MagicMock:
        settings = MagicMock()
        settings.brand_name = "Dermatouch"
        settings.timeout_ms = 30000
        settings.navigation_timeout_ms = 60000
        settings.retry_attempts = 3
        settings.retry_wait_seconds = 2.0
        settings.amazon_base_url = "https://www.amazon.in"
        settings.anthropic_api_key = "sk-ant-api03-realkey"
        settings.claude_max_tokens = 8192
        settings.claude_timeout_seconds = 120
        settings.normalization_batch_size = 20
        settings.smtp_host = "smtp.gmail.com"
        settings.smtp_port = 587
        settings.smtp_username = "user@gmail.com"
        settings.smtp_password = "pass"
        settings.email_enabled = True
        settings.email_from = "user@gmail.com"
        settings.google_credentials_filename = "credentials.json"
        settings.data_dir = Path("/tmp/test_data")
        settings.price_change_threshold = 10.0
        settings.marketplace_gap_threshold = 15.0
        for k, v in overrides.items():
            setattr(settings, k, v)
        return settings

    def test_valid_config(self) -> None:
        settings = self._make_settings()
        errors = validate_config(settings)
        real_errors = [e for e in errors if e.severity == "error"]
        assert len(real_errors) == 0

    def test_empty_brand(self) -> None:
        settings = self._make_settings(brand_name="")
        errors = validate_config(settings)
        assert any("BRAND_NAME" in e.field for e in errors)

    def test_invalid_timeout(self) -> None:
        settings = self._make_settings(timeout_ms=500)
        errors = validate_config(settings)
        assert any("TIMEOUT" in e.field for e in errors)

    def test_placeholder_api_key(self) -> None:
        settings = self._make_settings(anthropic_api_key="your-api-key-here")
        errors = validate_config(settings)
        # Should not be an error, but could be a warning
        assert isinstance(errors, list)

    def test_smtp_without_credentials(self) -> None:
        settings = self._make_settings(smtp_username="", smtp_password="")
        errors = validate_config(settings)
        assert any("SMTP" in e.field for e in errors)

    def test_error_severity(self) -> None:
        e = ValidationError(field="test", message="msg", severity="error")
        assert "ERROR" in str(e)

    def test_warning_severity(self) -> None:
        e = ValidationError(field="test", message="msg", severity="warning")
        assert "WARNING" in str(e)


# ── Graceful Shutdown ───────────────────────────────────────────


class TestGracefulShutdown:
    """Tests for GracefulShutdown."""

    def setup_method(self) -> None:
        GracefulShutdown.reset_singleton()

    def teardown_method(self) -> None:
        GracefulShutdown.reset_singleton()

    def test_singleton(self) -> None:
        a = GracefulShutdown()
        b = GracefulShutdown()
        assert a is b

    def test_register_and_unregister(self) -> None:
        gs = GracefulShutdown()
        gs.register("test", lambda: None)
        gs.unregister("test")
        assert len(gs._tasks) == 0

    def test_callback_execution_order(self) -> None:
        gs = GracefulShutdown()
        results = []
        gs.register("first", lambda: results.append("first"), priority=10)
        gs.register("second", lambda: results.append("second"), priority=1)
        gs._do_shutdown("TEST")
        assert results == ["second", "first"]

    def test_is_shutting_down(self) -> None:
        gs = GracefulShutdown()
        assert gs.is_shutting_down is False
        gs._do_shutdown("TEST")
        assert gs.is_shutting_down is True

    def test_double_shutdown_ignored(self) -> None:
        gs = GracefulShutdown()
        count = [0]
        gs.register("test", lambda: count.__setitem__(0, count[0] + 1))
        gs._do_shutdown("TEST")
        gs._do_shutdown("TEST")
        assert count[0] == 1


# ── Session Manager ─────────────────────────────────────────────


class TestSessionManager:
    """Tests for SessionManager."""

    def test_session_path(self, tmp_path: Path) -> None:
        manager = SessionManager(sessions_dir=tmp_path)
        path = manager._session_path("amazon")
        assert path.name == "amazon.json"

    def test_list_sessions_empty(self, tmp_path: Path) -> None:
        manager = SessionManager(sessions_dir=tmp_path)
        sessions = manager.list_sessions()
        assert len(sessions) == 0

    def test_clear_nonexistent(self, tmp_path: Path) -> None:
        manager = SessionManager(sessions_dir=tmp_path)
        result = manager.clear("nonexistent")
        assert result is False

    def test_clear_all(self, tmp_path: Path) -> None:
        manager = SessionManager(sessions_dir=tmp_path)
        (tmp_path / "test.json").write_text("{}")
        count = manager.clear_all()
        assert count == 1

    def test_stale_session_discarded(self, tmp_path: Path) -> None:
        import time as _time

        manager = SessionManager(sessions_dir=tmp_path, max_age_seconds=0.01)
        # Create a fake session file
        session_data = {
            "_metadata": {
                "marketplace": "amazon",
                "saved_at": _time.time() - 100,
                "saved_at_iso": "2020-01-01T00:00:00",
            },
            "cookies": [],
        }
        (tmp_path / "amazon.json").write_text(json.dumps(session_data))

        # Should discard stale session
        mock_browser = MagicMock()
        result = manager.restore("amazon", mock_browser)
        assert result is None
