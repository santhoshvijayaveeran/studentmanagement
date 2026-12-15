"""Tests for email provider validation and the configuration command."""

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from .logging_utils import classify_error, sanitize_error
from .providers import (
    CONSOLE_BACKEND,
    LOCMEM_BACKEND,
    SMTP_BACKEND,
    validate_email_config,
)

GOOD_SMTP = {
    'DEBUG': False,
    'EMAIL_PROVIDER': 'gmail',
    'EMAIL_BACKEND': SMTP_BACKEND,
    'EMAIL_HOST': 'smtp.gmail.com',
    'EMAIL_PORT': 587,
    'EMAIL_USE_TLS': True,
    'EMAIL_USE_SSL': False,
    'EMAIL_HOST_USER': 'sender@example.edu',
    'EMAIL_HOST_PASSWORD': 'not-a-real-password',
    'DEFAULT_FROM_EMAIL': 'sender@example.edu',
    'SUPPORT_EMAIL': 'support@example.edu',
    'FRONTEND_BASE_URL': 'https://portal.example.edu',
    'ALLOWED_HOSTS': ['portal.example.edu'],
    'SECRET_KEY': 'a' * 60,
    'NOTIFICATIONS_ASYNC_EMAIL': True,
    'CELERY_BROKER_URL': 'redis://localhost:6379/0',
}


class EmailProviderValidationTests(SimpleTestCase):
    @override_settings(**GOOD_SMTP)
    def test_good_smtp_configuration_has_no_issues(self):
        self.assertEqual(validate_email_config(), [])

    @override_settings(**{**GOOD_SMTP, 'EMAIL_BACKEND': CONSOLE_BACKEND})
    def test_console_backend_is_blocked_in_production(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.E001', codes)

    @override_settings(**{**GOOD_SMTP, 'NOTIFICATIONS_ASYNC_EMAIL': False})
    def test_inline_delivery_warns_in_production(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.W002', codes)

    @override_settings(**{**GOOD_SMTP, 'EMAIL_HOST_USER': ''})
    def test_missing_smtp_username_is_an_error(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.E006', codes)

    @override_settings(**{**GOOD_SMTP, 'EMAIL_HOST_PASSWORD': ''})
    def test_missing_smtp_password_is_an_error(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.E007', codes)

    @override_settings(**{**GOOD_SMTP, 'DEFAULT_FROM_EMAIL': 'other@example.edu'})
    def test_gmail_sender_mismatch_warns(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.W004', codes)

    @override_settings(**{**GOOD_SMTP, 'EMAIL_USE_SSL': True})
    def test_tls_and_ssl_together_is_an_error(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.E005', codes)

    @override_settings(**{**GOOD_SMTP, 'FRONTEND_BASE_URL': 'http://portal.example.edu'})
    def test_non_https_frontend_warns(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.W006', codes)

    @override_settings(**{**GOOD_SMTP, 'ALLOWED_HOSTS': ['*']})
    def test_wildcard_allowed_hosts_warns(self):
        codes = {issue.code for issue in validate_email_config()}
        self.assertIn('notifications.W007', codes)


class CheckEmailConfigCommandTests(SimpleTestCase):
    @override_settings(**GOOD_SMTP)
    def test_command_passes_for_good_configuration(self):
        # Must not raise.
        call_command('check_email_config')

    @override_settings(**{**GOOD_SMTP, 'EMAIL_BACKEND': CONSOLE_BACKEND})
    def test_command_fails_for_blocking_error(self):
        with self.assertRaises(CommandError):
            call_command('check_email_config')

    @override_settings(**{**GOOD_SMTP, 'NOTIFICATIONS_ASYNC_EMAIL': False})
    def test_strict_mode_fails_on_warning(self):
        with self.assertRaises(CommandError):
            call_command('check_email_config', strict=True)

    @override_settings(
        DEBUG=True,
        EMAIL_PROVIDER='locmem',
        EMAIL_BACKEND=LOCMEM_BACKEND,
        DEFAULT_FROM_EMAIL='sender@example.edu',
        INSTITUTION_NAME='Test Institution',
    )
    def test_send_test_uses_the_configured_backend_only_when_requested(self):
        call_command('check_email_config', send_test='recipient@example.edu')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('recipient@example.edu', mail.outbox[0].to)


class EmailErrorLoggingTests(SimpleTestCase):
    def test_credential_bearing_errors_are_redacted(self):
        from smtplib import SMTPAuthenticationError

        message = sanitize_error(
            SMTPAuthenticationError(535, b'535 Username and Password not accepted: s3cret')
        )
        self.assertNotIn('s3cret', message)
        self.assertIn('redacted', message)

    def test_non_sensitive_errors_keep_their_detail(self):
        from smtplib import SMTPConnectError

        message = sanitize_error(SMTPConnectError(421, b'4.4.1 connection timed out'))
        self.assertIn('SMTPConnectError', message)
        self.assertIn('timed out', message)

    def test_error_classification(self):
        import errno
        import socket
        from smtplib import SMTPAuthenticationError, SMTPConnectError

        self.assertEqual(
            classify_error(SMTPAuthenticationError(535, b'bad')), 'smtp_authentication'
        )
        self.assertEqual(classify_error(SMTPConnectError(421, b'bad')), 'smtp_connection')
        self.assertEqual(classify_error(socket.timeout('timed out')), 'smtp_timeout')
        self.assertEqual(
            classify_error(ConnectionRefusedError(111, 'Connection refused')), 'smtp_connection'
        )
        self.assertEqual(
            classify_error(OSError(errno.ENETUNREACH, 'Network is unreachable')), 'smtp_connection'
        )
        self.assertEqual(
            classify_error(OSError(errno.ETIMEDOUT, 'timed out')), 'smtp_timeout'
        )
        self.assertEqual(classify_error(ValueError('bad')), 'delivery_error')
