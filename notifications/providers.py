"""Email provider profiles and configuration validation.

The project deliberately uses Django's email backends rather than vendor SDKs.
Every supported provider (Gmail, Brevo, SendGrid, SES, ...) speaks SMTP, so
switching providers is an environment change, not a code change.

This module centralizes the provider catalogue and a non-destructive
configuration audit used by:

* the ``check_email_config`` management command, and
* the ``check --deploy`` system check (``notifications/checks.py``).

It never prints or returns credential values.
"""

from __future__ import annotations

from dataclasses import dataclass
from email.utils import parseaddr

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

SMTP_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
CONSOLE_BACKEND = 'django.core.mail.backends.console.EmailBackend'
LOCMEM_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
FILE_BACKEND = 'django.core.mail.backends.filebased.EmailBackend'


@dataclass(frozen=True)
class ProviderProfile:
    key: str
    label: str
    backend: str
    host: str
    port: int | None
    use_tls: bool
    notes: str


PROVIDERS: dict[str, ProviderProfile] = {
    'console': ProviderProfile(
        key='console',
        label='Console (development)',
        backend=CONSOLE_BACKEND,
        host='',
        port=None,
        use_tls=False,
        notes='Prints messages to the server log. Never use in production.',
    ),
    'locmem': ProviderProfile(
        key='locmem',
        label='In-memory (tests)',
        backend=LOCMEM_BACKEND,
        host='',
        port=None,
        use_tls=False,
        notes='Captures messages in django.core.mail.outbox.',
    ),
    'gmail': ProviderProfile(
        key='gmail',
        label='Gmail / Google Workspace SMTP',
        backend=SMTP_BACKEND,
        host='smtp.gmail.com',
        port=587,
        use_tls=True,
        notes='Requires 2-Step Verification and an App Password. Low volume only.',
    ),
    'brevo': ProviderProfile(
        key='brevo',
        label='Brevo SMTP relay',
        backend=SMTP_BACKEND,
        host='smtp-relay.brevo.com',
        port=587,
        use_tls=True,
        notes='Recommended for production volume; verify the sender domain.',
    ),
    'sendgrid': ProviderProfile(
        key='sendgrid',
        label='SendGrid SMTP',
        backend=SMTP_BACKEND,
        host='smtp.sendgrid.net',
        port=587,
        use_tls=True,
        notes='Username must be "apikey"; password is the API key.',
    ),
    'ses': ProviderProfile(
        key='ses',
        label='Amazon SES SMTP',
        backend=SMTP_BACKEND,
        host='',
        port=587,
        use_tls=True,
        notes='Use the region-specific SMTP endpoint and SMTP credentials.',
    ),
    'smtp': ProviderProfile(
        key='smtp',
        label='Generic SMTP',
        backend=SMTP_BACKEND,
        host='',
        port=587,
        use_tls=True,
        notes='Any standards-compliant SMTP relay.',
    ),
}

_SMTP_PROVIDERS = {'gmail', 'brevo', 'sendgrid', 'ses', 'smtp'}


@dataclass(frozen=True)
class ConfigIssue:
    level: str  # "error" or "warning"
    code: str
    message: str
    hint: str = ''


def get_provider() -> str:
    return (getattr(settings, 'EMAIL_PROVIDER', '') or 'smtp').lower()


def get_provider_profile(provider: str | None = None) -> ProviderProfile | None:
    return PROVIDERS.get((provider or get_provider()).lower())


def _email_address(value: str) -> str:
    _, address = parseaddr(value or '')
    return (address or '').strip()


def _is_valid_email(value: str) -> bool:
    address = _email_address(value)
    if not address:
        return False
    try:
        validate_email(address)
        return True
    except (ValidationError, TypeError, ValueError):
        return False


def _same_address(left: str, right: str) -> bool:
    return _email_address(left).lower() == _email_address(right).lower()


def validate_email_config() -> list[ConfigIssue]:
    """Return configuration issues without exposing secret values.

    Errors are production-blocking; warnings are recommendations.
    """
    issues: list[ConfigIssue] = []
    provider = get_provider()
    backend = getattr(settings, 'EMAIL_BACKEND', '')
    debug = bool(getattr(settings, 'DEBUG', False))
    async_email = bool(getattr(settings, 'NOTIFICATIONS_ASYNC_EMAIL', False))
    host_user = (getattr(settings, 'EMAIL_HOST_USER', '') or '').strip()
    host_password = (getattr(settings, 'EMAIL_HOST_PASSWORD', '') or '').strip()
    from_email = (getattr(settings, 'DEFAULT_FROM_EMAIL', '') or '').strip()
    support_email = (getattr(settings, 'SUPPORT_EMAIL', '') or '').strip()
    frontend_url = (getattr(settings, 'FRONTEND_BASE_URL', '') or '').strip()

    if provider not in PROVIDERS:
        issues.append(ConfigIssue(
            level='warning',
            code='notifications.W001',
            message=f'Unknown EMAIL_PROVIDER "{provider}".',
            hint='Use one of: ' + ', '.join(sorted(PROVIDERS)),
        ))

    if backend == CONSOLE_BACKEND and not debug:
        issues.append(ConfigIssue(
            level='error',
            code='notifications.E001',
            message='Production is using the console email backend; no email will be delivered.',
            hint='Set EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend.',
        ))

    if backend == LOCMEM_BACKEND and not debug:
        issues.append(ConfigIssue(
            level='error',
            code='notifications.E002',
            message='The locmem email backend discards messages and must not be used in production.',
            hint='Set EMAIL_BACKEND to the SMTP backend.',
        ))

    if not async_email and not debug:
        issues.append(ConfigIssue(
            level='warning',
            code='notifications.W002',
            message='NOTIFICATIONS_ASYNC_EMAIL is disabled; email is sent inline from web requests.',
            hint='Set NOTIFICATIONS_ASYNC_EMAIL=True and run a Celery worker.',
        ))

    if backend == SMTP_BACKEND or provider in _SMTP_PROVIDERS:
        if not getattr(settings, 'EMAIL_HOST', ''):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E003',
                message='EMAIL_HOST is empty for an SMTP backend.',
                hint='Set the provider SMTP host (for example smtp.gmail.com).',
            ))

        port = getattr(settings, 'EMAIL_PORT', None)
        if not isinstance(port, int) or not (1 <= port <= 65535):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E004',
                message='EMAIL_PORT must be an integer between 1 and 65535.',
            ))

        if getattr(settings, 'EMAIL_USE_TLS', False) and getattr(settings, 'EMAIL_USE_SSL', False):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E005',
                message='EMAIL_USE_TLS and EMAIL_USE_SSL are both enabled.',
                hint='Use TLS on port 587 or SSL on port 465, never both.',
            ))

        if not host_user:
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E006',
                message='EMAIL_HOST_USER is empty for an SMTP backend.',
                hint='Set the SMTP login (for SendGrid use "apikey").',
            ))

        if not host_password:
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E007',
                message='EMAIL_HOST_PASSWORD is empty for an SMTP backend.',
                hint='Set the SMTP password or provider API key. Never commit it.',
            ))

        profile = get_provider_profile(provider)
        if profile and profile.host:
            configured_host = (getattr(settings, 'EMAIL_HOST', '') or '').lower()
            if configured_host and configured_host != profile.host.lower():
                issues.append(ConfigIssue(
                    level='warning',
                    code='notifications.W003',
                    message=(
                        f'EMAIL_HOST does not match the {profile.label} default '
                        f'({profile.host}).'
                    ),
                    hint='Confirm the relay host if you intentionally use a custom endpoint.',
                ))

    if not from_email:
        issues.append(ConfigIssue(
            level='error',
            code='notifications.E008',
            message='DEFAULT_FROM_EMAIL is empty.',
            hint='Set a verified sender address or a "Name <address>" value.',
        ))
    elif not _is_valid_email(from_email):
        issues.append(ConfigIssue(
            level='error',
            code='notifications.E009',
            message='DEFAULT_FROM_EMAIL does not contain a valid email address.',
        ))
    elif host_user and provider == 'gmail' and not _same_address(from_email, host_user):
        issues.append(ConfigIssue(
            level='warning',
            code='notifications.W004',
            message='DEFAULT_FROM_EMAIL differs from the authenticated Gmail account.',
            hint=(
                'Gmail only accepts the authenticated address or a verified '
                '"Send mail as" alias. Otherwise mail is rejected or rewritten.'
            ),
        ))

    if support_email and not _is_valid_email(support_email):
        issues.append(ConfigIssue(
            level='warning',
            code='notifications.W005',
            message='SUPPORT_EMAIL does not contain a valid email address.',
        ))

    if not debug:
        if not frontend_url:
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E010',
                message='FRONTEND_BASE_URL is empty; email call-to-action links will be broken.',
            ))
        elif not frontend_url.startswith('https://'):
            issues.append(ConfigIssue(
                level='warning',
                code='notifications.W006',
                message='FRONTEND_BASE_URL is not HTTPS.',
                hint='Use the public HTTPS portal URL in production.',
            ))

        if not getattr(settings, 'ALLOWED_HOSTS', []):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E011',
                message='ALLOWED_HOSTS is empty.',
            ))
        elif '*' in getattr(settings, 'ALLOWED_HOSTS', []):
            issues.append(ConfigIssue(
                level='warning',
                code='notifications.W007',
                message='ALLOWED_HOSTS contains a wildcard.',
                hint='List the real hostnames in production.',
            ))

        secret_key = getattr(settings, 'SECRET_KEY', '') or ''
        if secret_key.startswith('django-insecure-'):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E012',
                message='SECRET_KEY is the insecure development default.',
                hint='Generate a long random SECRET_KEY for production.',
            ))

        if async_email and not getattr(settings, 'CELERY_BROKER_URL', ''):
            issues.append(ConfigIssue(
                level='error',
                code='notifications.E013',
                message='NOTIFICATIONS_ASYNC_EMAIL is enabled but CELERY_BROKER_URL is empty.',
            ))

    return issues
