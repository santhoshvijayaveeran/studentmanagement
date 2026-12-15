"""Centralised notification and email delivery services.

Views, API endpoints and event handlers should call this module rather than
building/sending email directly.  The service owns validation, preferences,
notification records, delivery logs and transaction-safe task dispatch.
"""

from __future__ import annotations

import logging
from typing import Iterable

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.templatetags.static import static
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from .logging_utils import log_email_failure
from .models import EmailLog, EmailPreference, Notification, NotificationType

logger = logging.getLogger(__name__)

# The five Sanza University email designs are the single source of truth for
# every outgoing notification.  Legacy per-event template names are mapped onto
# these designs so business-event code keeps working unchanged.
STUDENT_NOTIFICATION_TEMPLATE = 'notifications/emails/student_notification.html'
EXAMINATION_RESULTS_TEMPLATE = 'notifications/emails/examination_results.html'
FACULTY_COMMUNICATION_TEMPLATE = 'notifications/emails/faculty_communication.html'
ADMINISTRATION_CIRCULAR_TEMPLATE = 'notifications/emails/administration_circular.html'
ADMISSION_OFFER_TEMPLATE = 'notifications/emails/admission_offer.html'

DEFAULT_TEMPLATE_BY_TYPE = {
    NotificationType.ACCOUNT: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.ATTENDANCE: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.ASSIGNMENT: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.EXAM: EXAMINATION_RESULTS_TEMPLATE,
    NotificationType.FEE: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.LEAVE: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.ANNOUNCEMENT: STUDENT_NOTIFICATION_TEMPLATE,
    NotificationType.SECURITY: STUDENT_NOTIFICATION_TEMPLATE,
}

_FACULTY_ROLES = {'faculty', 'staff'}
_ADMINISTRATION_ROLES = {'admin', 'principal', 'registrar', 'accountant', 'librarian'}

_SENSITIVE_CONTEXT_KEYS = {
    'password', 'new_password', 'old_password', 'token', 'secret',
    'api_key', 'smtp_password', 'authorization',
}


def _logo_url(site_url: str) -> str:
    """Return an absolute emblem URL for email clients."""
    configured = (getattr(settings, 'EMAIL_LOGO_URL', '') or '').strip()
    if configured:
        return configured
    return site_url.rstrip('/') + static('notifications/img/sanza-university-emblem.png')


def _recipient_details(notification: Notification) -> dict:
    """Collect presentation values without assuming a particular role."""
    user = notification.recipient
    details: dict[str, str] = {}
    full_name = user.get_full_name() or user.username
    role = getattr(user, 'role', '')

    details['recipient_role'] = role
    details['recipient_department'] = getattr(user, 'department', '') or ''

    student = getattr(user, 'student_profile', None)
    if student is not None:
        details.update({
            'student_name': student.name,
            'register_number': student.roll_number,
            'programme': student.program or student.degree or '',
            'program': student.program or student.degree or '',
            'department': student.get_department_display() if hasattr(student, 'get_department_display') else student.department,
            'academic_year': (
                f'{student.enrollment_year}–{student.enrollment_year + 1}'
                if getattr(student, 'enrollment_year', None) else ''
            ),
        })

    faculty = getattr(user, 'faculty_profile', None)
    if faculty is not None:
        details.update({
            'faculty_name': full_name,
            'employee_id': faculty.employee_id,
            'department': (
                faculty.get_department_display()
                if hasattr(faculty, 'get_department_display') else faculty.department
            ),
            'designation': (
                faculty.get_designation_display()
                if hasattr(faculty, 'get_designation_display') else ''
            ),
        })

    if not details.get('faculty_name'):
        details['faculty_name'] = full_name
    return details


def _base_context(notification: Notification, context: dict | None = None) -> dict:
    """Build the safe context shared by the Sanza email designs."""
    site_url = getattr(settings, 'FRONTEND_BASE_URL', 'http://localhost:8000')
    institution_name = getattr(settings, 'INSTITUTION_NAME', 'SANZA UNIVERSITY')
    support_email = getattr(settings, 'SUPPORT_EMAIL', settings.DEFAULT_FROM_EMAIL)
    recipient_name = (
        notification.recipient.get_full_name()
        or notification.recipient.username
    )
    safe = {
        'recipient_name': recipient_name,
        'recipient_email': notification.recipient.email,
        'title': notification.title,
        'subject': notification.title,
        'message': notification.message,
        'notification_type': notification.get_notification_type_display(),
        'notification_type_code': notification.notification_type,
        'notification_id': str(notification.pk),
        'notification_date': timezone.localtime(notification.created_at).strftime('%d %B %Y'),
        'institution_name': institution_name,
        'institution_subtitle': getattr(settings, 'INSTITUTION_SUBTITLE', 'A Deemed-to-be University'),
        'institution_tagline': getattr(settings, 'INSTITUTION_TAGLINE', 'Knowledge | Innovation | Excellence'),
        'institution_motto': getattr(settings, 'INSTITUTION_MOTTO', 'Empowering Minds. Building a Better Tomorrow.'),
        'institution_address': getattr(settings, 'INSTITUTION_ADDRESS', 'Tamil Nadu, India'),
        'institution_phone': getattr(settings, 'INSTITUTION_PHONE', '+91 XXXXXXXXXX'),
        'support_email': support_email,
        'website_url': getattr(settings, 'INSTITUTION_WEBSITE', 'https://www.sanzauniversity.edu'),
        'website_label': getattr(settings, 'INSTITUTION_WEBSITE_LABEL', 'www.sanzauniversity.edu'),
        'site_url': site_url,
        'logo_url': _logo_url(site_url),
        'current_year': timezone.now().year,
    }
    safe.update(_recipient_details(notification))
    # Security messages are mandatory, so they must not advertise an opt-out.
    if notification.notification_type != NotificationType.SECURITY:
        safe['preferences_url'] = site_url.rstrip('/') + '/notifications/preferences/'
        safe['unsubscribe_url'] = safe['preferences_url']
    for key, value in (context or {}).items():
        if key.lower() in _SENSITIVE_CONTEXT_KEYS:
            continue
        # Only store JSON-safe primitive values.
        if isinstance(value, (str, int, float, bool, type(None), list, dict)):
            safe[key] = value
    return safe


def _default_template_for(notification: Notification) -> str:
    """Choose a Sanza design while preserving the notification category."""
    template = DEFAULT_TEMPLATE_BY_TYPE.get(
        notification.notification_type, STUDENT_NOTIFICATION_TEMPLATE
    )
    role = getattr(notification.recipient, 'role', '')
    if notification.notification_type == NotificationType.EXAM:
        return template
    if role in _FACULTY_ROLES and notification.notification_type in {
        NotificationType.ACCOUNT, NotificationType.ANNOUNCEMENT,
    }:
        return FACULTY_COMMUNICATION_TEMPLATE
    if role in _ADMINISTRATION_ROLES and notification.notification_type in {
        NotificationType.ACCOUNT, NotificationType.ANNOUNCEMENT, NotificationType.LEAVE,
    }:
        return ADMINISTRATION_CIRCULAR_TEMPLATE
    return template


def get_or_create_preferences(user) -> EmailPreference:
    prefs, _ = EmailPreference.objects.get_or_create(user=user)
    return prefs


def email_is_allowed(user, notification_type: str) -> bool:
    if not user:
        return False
    if notification_type == NotificationType.SECURITY:
        return True
    # Account lifecycle mail (welcome, approval, rejection) must reach users
    # who are not active yet; other categories still respect ``is_active``.
    if not getattr(user, 'is_active', True) and notification_type != NotificationType.ACCOUNT:
        return False
    return get_or_create_preferences(user).allows(notification_type)


def validate_recipient_email(email: str) -> bool:
    try:
        validate_email(email)
        return True
    except (ValidationError, TypeError, ValueError):
        return False


def create_notification(
    recipient,
    title: str,
    message: str,
    notification_type: str = NotificationType.ANNOUNCEMENT,
    *,
    deduplication_key: str = '',
) -> tuple[Notification, bool]:
    """Create (or return an existing) in-app notification.

    Returns ``(notification, created)``.  The optional deduplication key lets
    event handlers safely re-run without spamming users.
    """
    if notification_type not in NotificationType.values:
        notification_type = NotificationType.ANNOUNCEMENT

    key = (deduplication_key or '').strip()
    if key:
        existing = Notification.objects.filter(
            recipient=recipient, deduplication_key=key
        ).first()
        if existing:
            return existing, False

    try:
        with transaction.atomic():
            notification = Notification.objects.create(
                recipient=recipient,
                title=title[:255],
                message=message,
                notification_type=notification_type,
                deduplication_key=key,
            )
        return notification, True
    except IntegrityError:
        # A concurrent request created the same deduplicated notification.
        # Return the winner instead of surfacing a database error.
        if key:
            existing = Notification.objects.filter(
                recipient=recipient, deduplication_key=key
            ).first()
            if existing:
                return existing, False
        raise


def queue_email(
    notification: Notification,
    *,
    template_name: str = '',
    context: dict | None = None,
    recipient_email: str | None = None,
    subject: str | None = None,
) -> EmailLog | None:
    """Create an EmailLog and dispatch delivery after the DB transaction.

    Returns ``None`` when the recipient has no valid address or has opted out
    of this category.  Security emails cannot be opted out of.
    """
    if notification is None:
        return None
    recipient_email = (recipient_email or notification.recipient.email or '').strip()
    if not recipient_email or not validate_recipient_email(recipient_email):
        logger.warning('Notification %s skipped: invalid recipient email', notification.pk)
        return None
    if not email_is_allowed(notification.recipient, notification.notification_type):
        logger.info(
            'Notification %s skipped by preference for user %s',
            notification.pk, notification.recipient_id,
        )
        return None

    template = template_name or _default_template_for(notification)
    safe_context = _base_context(notification, context)

    email_log = EmailLog.objects.create(
        notification=notification,
        recipient_email=recipient_email,
        subject=(subject or notification.title)[:255],
        template_name=template,
        context_data=safe_context,
        status=EmailLog.Status.PENDING,
    )
    dispatch_email(email_log)
    return email_log


def dispatch_email(email_log: EmailLog) -> None:
    """Hand an EmailLog to Celery, or run inline in local/test mode."""
    from .tasks import send_notification_email

    log_id = str(email_log.pk)
    if getattr(settings, 'NOTIFICATIONS_ASYNC_EMAIL', False):
        transaction.on_commit(lambda: send_notification_email.delay(log_id))
    else:
        # ``apply`` executes the task in-process and still uses the task's
        # retry/error handling; no Redis connection is required for dev/tests.
        send_notification_email.apply(args=[log_id])


def send_html_email(email_log: EmailLog) -> bool:
    """Render and send one EmailLog using a multipart email message.

    This function is intentionally idempotent at the caller level; the task
    layer is responsible for locking and status transitions.
    """
    context = dict(email_log.context_data or {})
    context.setdefault('email_log', email_log)
    try:
        html_body = render_to_string(email_log.template_name, context)
    except Exception:
        logger.exception('Email template %s could not be rendered', email_log.template_name)
        html_body = None

    if html_body:
        text_body = strip_tags(html_body)
        message = EmailMultiAlternatives(
            subject=email_log.subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email_log.recipient_email],
        )
        message.attach_alternative(html_body, 'text/html')
    else:
        from django.core.mail import EmailMessage
        message = EmailMessage(
            subject=email_log.subject,
            body=strip_tags(email_log.context_data.get('message', '')),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email_log.recipient_email],
        )

    try:
        sent = message.send(fail_silently=False)
    except Exception as exc:
        # Log a categorised, redacted entry before the task marks the EmailLog
        # as failed so operators can see SMTP auth/connection/timeout causes.
        log_email_failure(
            logger,
            exc,
            recipient=email_log.recipient_email,
            email_log_id=email_log.pk,
        )
        raise
    if not sent:
        raise RuntimeError('SMTP backend did not accept the email')
    return True


def send_notification(
    recipient,
    title: str,
    message: str,
    notification_type: str = NotificationType.ANNOUNCEMENT,
    *,
    template_name: str = '',
    context: dict | None = None,
    deduplication_key: str = '',
    subject: str | None = None,
) -> Notification:
    """Create a notification and queue its email in one convenient call."""
    notification, created = create_notification(
        recipient,
        title,
        message,
        notification_type,
        deduplication_key=deduplication_key,
    )
    if created:
        queue_email(
            notification,
            template_name=template_name,
            context=context,
            subject=subject,
        )
    return notification


def notify_user(user, title: str, message: str, notification_type: str = NotificationType.ANNOUNCEMENT, **kwargs):
    return send_notification(user, title, message, notification_type, **kwargs)


def notify_users(
    users: Iterable,
    title: str,
    message: str,
    notification_type: str = NotificationType.ANNOUNCEMENT,
    **kwargs,
) -> list[Notification]:
    """Send to multiple users with a configurable bulk safety cap."""
    limit = int(getattr(settings, 'NOTIFICATIONS_MAX_BULK_RECIPIENTS', 500))
    unique_users = {}
    for user in users:
        if user is not None and getattr(user, 'pk', None):
            unique_users[user.pk] = user
    recipients = list(unique_users.values())[:limit]
    results = []
    for user in recipients:
        try:
            results.append(send_notification(user, title, message, notification_type, **kwargs))
        except Exception:
            logger.exception('Could not notify user %s', getattr(user, 'pk', None))
    return results


def retry_failed_email(email_log: EmailLog | str) -> bool:
    """Reset an eligible failed log and dispatch it again.

    A manual retry starts a fresh attempt budget.  Without resetting
    ``attempts`` a log that already reached the configured maximum would fail
    again on its very first attempt, which defeated the retry button.
    """
    log_id = email_log.pk if isinstance(email_log, EmailLog) else email_log
    updated = EmailLog.objects.filter(
        pk=log_id, status=EmailLog.Status.FAILED
    ).update(
        status=EmailLog.Status.PENDING,
        error_message='',
        attempts=0,
    )
    if not updated:
        return False
    log = EmailLog.objects.get(pk=log_id)
    dispatch_email(log)
    return True


class AnnouncementError(Exception):
    """Raised when a bulk announcement cannot be accepted safely."""

    def __init__(self, message: str, code: str = 'invalid'):
        super().__init__(message)
        self.code = code


def _announcement_rate_limit() -> int:
    return int(getattr(settings, 'NOTIFICATIONS_ANNOUNCEMENT_RATE_LIMIT', 20))


def _announcement_rate_window() -> int:
    return int(getattr(settings, 'NOTIFICATIONS_ANNOUNCEMENT_RATE_WINDOW', 3600))


def announcement_quota_available(user) -> bool:
    """Atomically consume one unit of the sender's announcement quota."""
    limit = _announcement_rate_limit()
    if limit <= 0:
        return True
    window = _announcement_rate_window()
    cache_key = f'notifications:announce:{getattr(user, "pk", "anonymous")}'
    # ``add`` only initialises a missing counter; ``incr`` is atomic on Redis
    # and LocMemCache, so concurrent requests cannot both slip under the cap.
    cache.add(cache_key, 0, timeout=window)
    try:
        current = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window)
        current = 1
    return current <= limit


def resolve_announcement_recipients(roles=None, user_ids=None):
    """Return the active users targeted by a principal announcement."""
    from students.models import User

    roles = set(roles or [])
    recipients = User.objects.none()
    role_q = set()
    if 'student' in roles:
        role_q.add('student')
    if roles & {'staff', 'faculty'}:
        role_q.update({'staff', 'faculty'})
    if roles & {'principal', 'admin'}:
        role_q.update({'principal', 'admin'})
    if role_q:
        recipients = User.objects.filter(role__in=role_q, is_active=True)

    if user_ids:
        explicit = User.objects.filter(pk__in=user_ids, is_active=True)
        recipients = (recipients | explicit).distinct() if role_q else explicit

    return recipients.filter(is_active=True).distinct()


def send_announcement(sender, *, title, message, roles=None, user_ids=None, send_email=True):
    """Shared bulk-announcement pipeline used by both the API and HTML UI.

    Enforces the same validation, rate limit and recipient cap on every
    surface so a caller cannot bypass safety by choosing a different view.
    """
    title = (title or '').strip()
    message = (message or '').strip()
    if not title or not message:
        raise AnnouncementError('Title and message are required.', code='invalid')

    if not announcement_quota_available(sender):
        raise AnnouncementError(
            'Announcement rate limit exceeded. Try again later.',
            code='rate_limited',
        )

    recipients = resolve_announcement_recipients(roles, user_ids)
    recipient_count = recipients.count()
    if recipient_count == 0:
        raise AnnouncementError(
            'Select at least one recipient group.', code='no_recipients'
        )

    max_recipients = int(getattr(settings, 'NOTIFICATIONS_MAX_BULK_RECIPIENTS', 500))
    if recipient_count > max_recipients:
        raise AnnouncementError(
            f'Recipient list exceeds the {max_recipients} limit.',
            code='too_many_recipients',
        )

    if send_email:
        from .events import send_announcement as send_announcement_event

        created = len(send_announcement_event(recipients, title, message, sender=sender))
    else:
        created = 0
        for user in recipients:
            try:
                create_notification(
                    user, title, message, NotificationType.ANNOUNCEMENT
                )
                created += 1
            except Exception:
                logger.exception('Could not create announcement for user %s', user.pk)

    return {'recipients': recipient_count, 'notifications_created': created}


def email_preferences_for(user) -> EmailPreference:
    """Public helper for serializers/views."""
    return get_or_create_preferences(user)
