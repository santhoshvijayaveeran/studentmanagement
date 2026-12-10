"""Celery tasks for reliable email delivery.

Delivery state lives in ``EmailLog``; tasks are therefore idempotent and can
safely be retried by Celery or by an administrator.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import EmailLog

logger = logging.getLogger(__name__)

DEFAULT_MAX_ATTEMPTS = 5


def _max_attempts() -> int:
    return int(getattr(settings, 'NOTIFICATIONS_MAX_EMAIL_ATTEMPTS', DEFAULT_MAX_ATTEMPTS))


def _sanitize_error(error: Exception) -> str:
    message = str(error) or error.__class__.__name__
    lowered = message.lower()
    for marker in ('password', 'secret', 'token', 'credential'):
        if marker in lowered:
            return f'{error.__class__.__name__}: delivery failed'
    return f'{error.__class__.__name__}: {message}'[:2000]


def _is_permanent(error: Exception) -> bool:
    from smtplib import SMTPRecipientsRefused, SMTPAuthenticationError
    from django.core.exceptions import ValidationError
    from django.core.mail import BadHeaderError

    return isinstance(error, (
        SMTPRecipientsRefused,
        SMTPAuthenticationError,
        BadHeaderError,
        ValidationError,
        UnicodeError,
        ValueError,
    ))


@shared_task(bind=True, max_retries=DEFAULT_MAX_ATTEMPTS, acks_late=True, ignore_result=True)
def send_notification_email(self, email_log_id: str):
    """Deliver one email, with bounded exponential-backoff retries."""
    from .services import send_html_email

    try:
        with transaction.atomic():
            log = (
                EmailLog.objects.select_for_update(of=('self',))
                .select_related('notification')
                .filter(pk=email_log_id)
                .first()
            )
            if log is None:
                return {'status': 'missing'}
            if log.status == EmailLog.Status.SENT:
                return {'status': 'already_sent'}
            if (
                log.status == EmailLog.Status.PROCESSING
                and log.updated_at > timezone.now() - timedelta(minutes=10)
            ):
                return {'status': 'in_progress'}
            log.mark_processing()

        send_html_email(log)
        log.mark_sent()
        return {'status': 'sent', 'id': str(log.pk)}

    except EmailLog.DoesNotExist:
        return {'status': 'missing'}
    except Exception as exc:  # noqa: BLE001 - task boundary must not leak
        logger.warning('Email delivery failed for %s: %s', email_log_id, exc)
        safe_error = _sanitize_error(exc)
        log = EmailLog.objects.filter(pk=email_log_id).first()
        if log is None:
            return {'status': 'missing'}

        permanent = _is_permanent(exc)
        can_retry = (
            not permanent
            and getattr(settings, 'NOTIFICATIONS_ASYNC_EMAIL', False)
            and log.attempts < _max_attempts()
        )
        if can_retry:
            log.status = EmailLog.Status.PENDING
            log.error_message = safe_error
            log.save(update_fields=['status', 'error_message', 'updated_at'])
            countdown = min(60 * (2 ** max(log.attempts - 1, 0)), 3600)
            raise self.retry(exc=exc, countdown=countdown)

        log.status = EmailLog.Status.FAILED
        log.error_message = safe_error
        log.save(update_fields=['status', 'error_message', 'updated_at'])
        return {'status': 'failed', 'id': str(log.pk)}


@shared_task(ignore_result=True)
def send_bulk_notification_email(email_log_ids: list[str]):
    """Queue a list of existing EmailLog records for delivery."""
    queued = 0
    for log_id in email_log_ids or []:
        if getattr(settings, 'NOTIFICATIONS_ASYNC_EMAIL', False):
            send_notification_email.delay(str(log_id))
        else:
            send_notification_email.apply(args=[str(log_id)])
        queued += 1
    return {'queued': queued}


@shared_task(ignore_result=True)
def retry_failed_email(email_log_id: str):
    """Retry one failed EmailLog, provided it is still eligible."""
    from .services import retry_failed_email as retry_service

    return {'retried': retry_service(str(email_log_id))}


@shared_task(ignore_result=True)
def reap_stuck_email_logs():
    """Recover emails abandoned by a crashed worker."""
    from .jobs import reap_stuck_email_logs as job

    return job()


@shared_task(ignore_result=True)
def send_fee_reminders():
    """Daily fee-reminder sweep (see ``notifications.jobs``)."""
    from .jobs import send_fee_reminders as job

    return job()


@shared_task(ignore_result=True)
def send_low_attendance_alerts():
    """Periodic low-attendance sweep."""
    from .jobs import send_low_attendance_alerts as job

    return job()


@shared_task(ignore_result=True)
def purge_email_logs():
    """Retention job for delivery audit rows."""
    from .jobs import purge_email_logs as job

    return job()
