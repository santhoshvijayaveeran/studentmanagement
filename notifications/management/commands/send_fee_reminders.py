"""Send fee reminders for fees that are due soon or recently overdue."""

from django.core.management.base import BaseCommand

from notifications.jobs import send_fee_reminders


class Command(BaseCommand):
    help = 'Queue fee reminders for unpaid fees due soon or recently overdue.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=None,
            help='How many days before the due date to remind (default: settings).',
        )

    def handle(self, *args, **options):
        result = send_fee_reminders(days=options.get('days'))
        self.stdout.write(
            self.style.SUCCESS(
                f"Checked {result['checked']} fee(s); queued {result['queued']} reminder(s)."
            )
        )
