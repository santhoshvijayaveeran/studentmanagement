"""Audit the email/notification configuration without sending mail.

Examples::

    python manage.py check_email_config
    python manage.py check_email_config --strict
    python manage.py check_email_config --send-test admin@example.edu

``--strict`` exits non-zero when any warning is present, which is useful in
deployment pipelines. ``--send-test`` is the only mode that sends a real email
and must never be used in automated tests.
"""

from __future__ import annotations

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError

from ...providers import get_provider_profile, validate_email_config


class Command(BaseCommand):
    help = 'Validate email provider settings and optionally send a test message.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--strict',
            action='store_true',
            help='Exit non-zero when warnings are present, not only errors.',
        )
        parser.add_argument(
            '--send-test',
            metavar='EMAIL',
            default='',
            help='Send a real test email to this address (explicit opt-in).',
        )

    def handle(self, *args, **options):
        provider = getattr(settings, 'EMAIL_PROVIDER', 'unknown')
        profile = get_provider_profile(provider)
        self.stdout.write(self.style.MIGRATE_HEADING('Email configuration'))
        self.stdout.write(f'  provider        : {provider}')
        if profile:
            self.stdout.write(f'  profile         : {profile.label}')
        self.stdout.write(f'  backend         : {settings.EMAIL_BACKEND}')
        self.stdout.write(f'  host / port     : {settings.EMAIL_HOST}:{settings.EMAIL_PORT}')
        self.stdout.write(f'  TLS / SSL       : {settings.EMAIL_USE_TLS} / {settings.EMAIL_USE_SSL}')
        self.stdout.write(f'  host user set   : {bool(settings.EMAIL_HOST_USER)}')
        self.stdout.write(f'  password set    : {bool(settings.EMAIL_HOST_PASSWORD)}')
        self.stdout.write(f'  from address    : {settings.DEFAULT_FROM_EMAIL}')
        self.stdout.write(f'  support address : {settings.SUPPORT_EMAIL}')
        self.stdout.write(f'  frontend URL    : {settings.FRONTEND_BASE_URL}')
        self.stdout.write(f'  async delivery  : {settings.NOTIFICATIONS_ASYNC_EMAIL}')
        self.stdout.write('')

        issues = validate_email_config()
        errors = [issue for issue in issues if issue.level == 'error']
        warnings = [issue for issue in issues if issue.level == 'warning']

        if not issues:
            self.stdout.write(self.style.SUCCESS('No configuration issues found.'))
        for issue in errors:
            self.stdout.write(self.style.ERROR(f'ERROR {issue.code}: {issue.message}'))
            if issue.hint:
                self.stdout.write(f'      hint: {issue.hint}')
        for issue in warnings:
            self.stdout.write(self.style.WARNING(f'WARN  {issue.code}: {issue.message}'))
            if issue.hint:
                self.stdout.write(f'      hint: {issue.hint}')

        recipient = (options.get('send_test') or '').strip()
        if recipient:
            self.stdout.write('')
            self.stdout.write(f'Sending test email to {recipient} ...')
            try:
                sent = send_mail(
                    subject=f'[{settings.INSTITUTION_NAME}] Email configuration test',
                    message=(
                        'This is a test message from the Student Management System. '
                        'If you received it, SMTP delivery is working.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[recipient],
                    fail_silently=False,
                )
            except Exception as exc:  # noqa: BLE001 - operator-facing command
                # Do not echo provider responses that may contain credentials.
                raise CommandError(
                    f'Test email failed ({exc.__class__.__name__}). '
                    'Check the worker/server logs for details.'
                ) from exc
            if not sent:
                raise CommandError('The email backend did not accept the test message.')
            self.stdout.write(self.style.SUCCESS('Test email accepted by the backend.'))

        if errors:
            raise CommandError(
                f'{len(errors)} configuration error(s) and {len(warnings)} warning(s) found.'
            )
        if warnings and options.get('strict'):
            raise CommandError(
                f'{len(warnings)} configuration warning(s) found with --strict enabled.'
            )
        return None
