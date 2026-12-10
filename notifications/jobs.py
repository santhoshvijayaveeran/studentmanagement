"""Reusable background jobs for the notification system.

The functions here contain no Celery-specific code so they can be exercised
from management commands, tests, or a cron entry.  ``notifications.tasks``
wraps them for Celery beat.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from .models import EmailLog

logger = logging.getLogger(__name__)


def _stuck_cutoff():
    minutes = int(getattr(settings, 'NOTIFICATIONS_STUCK_EMAIL_MINUTES', 15))
    return timezone.now() - timedelta(minutes=minutes)


def reap_stuck_email_logs(batch_size: int = 200) -> dict:
    """Recover emails abandoned by a crashed or restarted worker.

    * ``PROCESSING`` rows older than the threshold are reset and re-dispatched.
    * ``PENDING`` rows that were never picked up are re-dispatched.

    The batch size keeps a single run bounded if a large backlog accumulates.
    """
    from .services import dispatch_email

    cutoff = _stuck_cutoff()
    recovered = 0
    requeued = 0

    stuck = list(
        EmailLog.objects.filter(
            status=EmailLog.Status.PROCESSING, updated_at__lt=cutoff
        ).order_by('updated_at')[:batch_size]
    )
    for log in stuck:
        log.status = EmailLog.Status.PENDING
        log.error_message = 'Recovered after processing timeout'
        log.save(update_fields=['status', 'error_message', 'updated_at'])
        dispatch_email(log)
        recovered += 1

    remaining = max(batch_size - recovered, 0)
    if remaining:
        pending = list(
            EmailLog.objects.filter(
                status=EmailLog.Status.PENDING, updated_at__lt=cutoff
            ).order_by('updated_at')[:remaining]
        )
        for log in pending:
            dispatch_email(log)
            requeued += 1

    if recovered or requeued:
        logger.info(
            'Reaped email logs: recovered=%s requeued=%s', recovered, requeued
        )
    return {'recovered': recovered, 'requeued': requeued}


def send_fee_reminders(days: int | None = None) -> dict:
    """Send reminders for fees due soon or recently overdue.

    Deduplication keys are per fee and due date, so running this command twice
    in a day cannot send the same reminder twice.
    """
    from students.models import Fee

    from . import events

    if days is None:
        days = int(getattr(settings, 'NOTIFICATIONS_FEE_REMINDER_DAYS', 7))
    today = timezone.localdate()
    target = today + timedelta(days=days)
    overdue_floor = today - timedelta(days=30)

    fees = (
        Fee.objects.exclude(payment_status='paid')
        .filter(due_date__lte=target, due_date__gte=overdue_floor)
        .select_related('student__user')
        .order_by('due_date')
    )
    checked = queued = 0
    for fee in fees:
        checked += 1
        if not getattr(fee.student, 'user_id', None):
            continue
        try:
            events.fee_reminder(fee, (fee.due_date - today).days)
            queued += 1
        except Exception:
            logger.exception('Could not queue fee reminder for fee %s', fee.pk)
    return {'checked': checked, 'queued': queued}


def send_low_attendance_alerts(threshold: float = 75.0, min_records: int = 5) -> dict:
    """Notify students (and principals) whose attendance falls below a threshold."""
    from students.models import Enrollment

    from . import events

    enrollments = (
        Enrollment.objects.filter(status='enrolled')
        .annotate(
            total_records=Count('attendances'),
            attended_records=Count(
                'attendances',
                filter=~Q(attendances__status='absent'),
            ),
        )
        .filter(total_records__gte=min_records)
        .select_related('student__user', 'course')
    )
    checked = queued = 0
    for enrollment in enrollments:
        checked += 1
        student = enrollment.student
        if not getattr(student, 'user_id', None):
            continue
        percentage = (enrollment.attended_records / enrollment.total_records) * 100
        if percentage >= threshold:
            continue
        try:
            events.low_attendance(student, enrollment.course, percentage)
            queued += 1
        except Exception:
            logger.exception(
                'Could not queue low-attendance alert for enrollment %s',
                enrollment.pk,
            )
    return {'checked': checked, 'queued': queued}


def purge_email_logs(days: int | None = None) -> dict:
    """Delete old delivery logs while preserving in-flight rows."""
    if days is None:
        days = int(getattr(settings, 'NOTIFICATIONS_EMAIL_LOG_RETENTION_DAYS', 180))
    cutoff = timezone.now() - timedelta(days=days)
    queryset = EmailLog.objects.filter(created_at__lt=cutoff).exclude(
        status=EmailLog.Status.PROCESSING
    )
    deleted, _ = queryset.delete()
    return {'deleted': deleted, 'cutoff': cutoff.isoformat()}
