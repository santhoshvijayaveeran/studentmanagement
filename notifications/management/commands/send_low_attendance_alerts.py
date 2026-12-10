"""Queue low-attendance alerts for students below the required threshold."""

from django.core.management.base import BaseCommand

from notifications.jobs import send_low_attendance_alerts


class Command(BaseCommand):
    help = 'Notify students and principals about low attendance.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--threshold',
            type=float,
            default=75.0,
            help='Attendance percentage below which an alert is sent (default: 75).',
        )
        parser.add_argument(
            '--min-records',
            type=int,
            default=5,
            help='Minimum attendance records before evaluating a course (default: 5).',
        )

    def handle(self, *args, **options):
        result = send_low_attendance_alerts(
            threshold=options['threshold'], min_records=options['min_records']
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Checked {result['checked']} enrollment(s); "
                f"queued {result['queued']} alert(s)."
            )
        )
