"""Recover email logs abandoned by a crashed or restarted worker."""

from django.core.management.base import BaseCommand

from notifications.jobs import reap_stuck_email_logs


class Command(BaseCommand):
    help = 'Reset and re-dispatch emails stuck in PROCESSING or stale PENDING.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--batch-size',
            type=int,
            default=200,
            help='Maximum number of rows to touch in one run (default: 200).',
        )

    def handle(self, *args, **options):
        result = reap_stuck_email_logs(batch_size=options['batch_size'])
        self.stdout.write(
            self.style.SUCCESS(
                f"Recovered {result['recovered']} processing log(s); "
                f"requeued {result['requeued']} pending log(s)."
            )
        )
