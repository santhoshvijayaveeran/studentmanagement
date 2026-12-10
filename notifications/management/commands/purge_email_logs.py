"""Delete old delivery audit rows according to the retention policy."""

from django.core.management.base import BaseCommand

from notifications.jobs import purge_email_logs


class Command(BaseCommand):
    help = 'Delete EmailLog rows older than the configured retention period.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=None,
            help='Retention period in days (default: settings).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report how many rows would be deleted without deleting them.',
        )

    def handle(self, *args, **options):
        if options.get('dry_run'):
            from datetime import timedelta

            from django.conf import settings
            from django.utils import timezone

            from notifications.models import EmailLog

            days = options.get('days') or getattr(
                settings, 'NOTIFICATIONS_EMAIL_LOG_RETENTION_DAYS', 180
            )
            cutoff = timezone.now() - timedelta(days=days)
            count = (
                EmailLog.objects.filter(created_at__lt=cutoff)
                .exclude(status=EmailLog.Status.PROCESSING)
                .count()
            )
            self.stdout.write(f'Would delete {count} log row(s) older than {cutoff}.')
            return

        result = purge_email_logs(days=options.get('days'))
        self.stdout.write(
            self.style.SUCCESS(
                f"Deleted {result['deleted']} log row(s) older than {result['cutoff']}."
            )
        )
