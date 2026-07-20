"""Tests for EmailSender with mocked SMTP."""

from __future__ import annotations

import smtplib
from unittest.mock import MagicMock, patch

import pytest

from src.email.email_sender import EmailResult, EmailSender, SmtpConfig


@pytest.fixture
def config() -> SmtpConfig:
    return SmtpConfig(
        host="smtp.gmail.com",
        port=587,
        username="user@gmail.com",
        password="secret",
        from_email="tracker@gmail.com",
    )


class TestEmailSender:
    """Tests for EmailSender.send()."""

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_success(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        sender = EmailSender(config)
        result = sender.send("recipient@test.com", "Subject", "<h1>Hi</h1>")

        assert result.success is True
        assert result.recipient == "recipient@test.com"
        assert result.error is None

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_calls_smtp_correctly(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        sender = EmailSender(config)
        sender.send("to@test.com", "Sub", "<p>Body</p>")

        mock_smtp_cls.assert_called_once_with(
            "smtp.gmail.com", 587, timeout=30.0
        )
        server = mock_smtp_cls.return_value
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("user@gmail.com", "secret")

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_failure_returns_error(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        server = mock_smtp_cls.return_value
        server.sendmail.side_effect = smtplib.SMTPException("Connection refused")

        sender = EmailSender(config, max_retries=1)
        result = sender.send("to@test.com", "Sub", "<p>Body</p>")

        assert result.success is False
        assert "Connection refused" in result.error

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_retries_on_smtp_exception(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        server = mock_smtp_cls.return_value
        server.sendmail.side_effect = [
            smtplib.SMTPException("Temp error"),
            None,
        ]

        sender = EmailSender(config, max_retries=2)
        result = sender.send("to@test.com", "Sub", "<p>Body</p>")

        assert result.success is True
        assert server.sendmail.call_count == 2

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_retries_on_os_error(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        server = mock_smtp_cls.return_value
        server.sendmail.side_effect = [
            OSError("Network unreachable"),
            None,
        ]

        sender = EmailSender(config, max_retries=2)
        result = sender.send("to@test.com", "Sub", "<p>Body</p>")

        assert result.success is True
        assert server.sendmail.call_count == 2

    @patch("src.email.email_sender.smtplib.SMTP")
    def test_send_exhausts_retries(self, mock_smtp_cls: MagicMock, config: SmtpConfig) -> None:
        server = mock_smtp_cls.return_value
        server.sendmail.side_effect = smtplib.SMTPException("Persistent error")

        sender = EmailSender(config, max_retries=3)
        result = sender.send("to@test.com", "Sub", "<p>Body</p>")

        assert result.success is False
        assert server.sendmail.call_count == 3

    def test_no_tls(self, config: SmtpConfig) -> None:
        no_tls = SmtpConfig(
            host="localhost", port=25, username="u", password="p",
            from_email="a@b.com", use_tls=False,
        )
        sender = EmailSender(no_tls)

        with patch("src.email.email_sender.smtplib.SMTP") as mock:
            sender.send("to@x.com", "S", "<p>B</p>")
            server = mock.return_value
            server.starttls.assert_not_called()

    @patch("src.email.email_sender.smtplib.SMTP_SSL")
    def test_port465_uses_smtp_ssl(self, mock_smtp_ssl_cls: MagicMock) -> None:
        ssl_config = SmtpConfig(
            host="smtp.gmail.com", port=465, username="u", password="p",
            from_email="a@b.com", use_tls=True,
        )
        sender = EmailSender(ssl_config)
        result = sender.send("to@x.com", "S", "<p>B</p>")

        assert result.success is True
        mock_smtp_ssl_cls.assert_called_once_with(
            "smtp.gmail.com", 465, timeout=30.0
        )

    def test_smtp_config_frozen(self, config: SmtpConfig) -> None:
        with pytest.raises(AttributeError):
            config.host = "changed"  # type: ignore[misc]

    def test_email_result_frozen(self) -> None:
        result = EmailResult(success=True, recipient="a@b.com")
        with pytest.raises(AttributeError):
            result.success = False  # type: ignore[misc]
