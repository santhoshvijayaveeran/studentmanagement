"""Database models for the email notification system.

The application deliberately keeps delivery state in the database.  This makes
the system auditable, lets Celery tasks be retried safely, and means a failed
background worker never loses a notification.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class NotificationType(models.TextChoices):
    """Notification categories used across the portal."""

    ACCOUNT = 'ACCOUNT', 'Account'
    ATTENDANCE = 'ATTENDANCE', 'Attendance'
    ASSIGNMENT = 'ASSIGNMENT', 'Assignment'
    EXAM = 'EXAM', 'Exam'
    FEE = 'FEE', 'Fee'
    LEAVE = 'LEAVE', 'Leave'
    ANNOUNCEMENT = 'ANNOUNCEMENT', 'Announcement'
    SECURITY = 'SECURITY', 'Security'


class Notification(models.Model):
    """An in-app notification addressed to a single user."""

    # Convenience aliases for integrations and tests.
    NOTIFICATION_TYPES = NotificationType.choices

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='email_notifications',
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.ANNOUNCEMENT,
        db_index=True,
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # Optional key supplied by a business event to make retries idempotent.
    deduplication_key = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Notifications'
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at'], name='notif_recipient_read_idx'),
            models.Index(fields=['notification_type', '-created_at'], name='notif_type_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['recipient', 'deduplication_key'],
                condition=~Q(deduplication_key=''),
                name='uniq_notification_recipient_dedupe_key',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.title} -> {self.recipient_id}'

    # Backwards-friendly aliases used by older templates.
    @property
    def subject(self) -> str:
        return self.title

    def mark_as_read(self, commit: bool = True) -> None:
        if not self.is_read:
            self.is_read = True
            if commit:
                self.save(update_fields=['is_read'])

    def mark_as_unread(self, commit: bool = True) -> None:
        if self.is_read:
            self.is_read = False
            if commit:
                self.save(update_fields=['is_read'])


class EmailLog(models.Model):
    """Delivery log for one email generated from a notification."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSING = 'PROCESSING', 'Processing'
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'

    STATUS_CHOICES = Status.choices
    PENDING = Status.PENDING
    PROCESSING = Status.PROCESSING
    SENT = Status.SENT
    FAILED = Status.FAILED

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name='email_logs',
        null=True,
        blank=True,
    )
    recipient_email = models.EmailField()
    subject = models.CharField(max_length=255)
    template_name = models.CharField(max_length=255, blank=True, default='')
    # Only non-sensitive presentation context is persisted here.
    context_data = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    attempts = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    provider_message_id = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Email logs'
        indexes = [
            models.Index(fields=['status', '-created_at'], name='emaillog_status_created_idx'),
            models.Index(fields=['recipient_email', '-created_at'], name='emaillog_recipient_idx'),
            models.Index(fields=['notification'], name='emaillog_notification_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.subject} -> {self.recipient_email} ({self.status})'

    def mark_processing(self) -> None:
        self.status = self.Status.PROCESSING
        self.attempts += 1
        self.error_message = ''
        self.save(update_fields=['status', 'attempts', 'error_message', 'updated_at'])

    def mark_sent(self, provider_message_id: str = '') -> None:
        self.status = self.Status.SENT
        self.sent_at = timezone.now()
        self.provider_message_id = provider_message_id or ''
        self.error_message = ''
        self.save(update_fields=[
            'status', 'sent_at', 'provider_message_id', 'error_message', 'updated_at',
        ])

    def mark_failed(self, error: str) -> None:
        self.status = self.Status.FAILED
        self.error_message = (error or '')[:2000]
        self.save(update_fields=['status', 'error_message', 'updated_at'])


class EmailPreference(models.Model):
    """Per-user opt-in/out settings for non-mandatory email categories."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='email_preferences',
    )
    account_emails = models.BooleanField(default=True)
    academic_emails = models.BooleanField(default=True)
    attendance_emails = models.BooleanField(default=True)
    fee_emails = models.BooleanField(default=True)
    announcement_emails = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Email preferences'

    def __str__(self) -> str:
        return f'Email preferences for {self.user_id}'

    def allows(self, notification_type: str) -> bool:
        """Return whether an email type may be sent to this user.

        Security messages are always delivered because they protect the
        account itself.  Unknown categories fall back to announcements so that
        new types are not silently dropped.
        """
        if notification_type == NotificationType.SECURITY:
            return True
        mapping = {
            NotificationType.ACCOUNT: self.account_emails,
            NotificationType.ATTENDANCE: self.attendance_emails,
            NotificationType.ASSIGNMENT: self.academic_emails,
            NotificationType.EXAM: self.academic_emails,
            NotificationType.FEE: self.fee_emails,
            NotificationType.LEAVE: self.academic_emails,
            NotificationType.ANNOUNCEMENT: self.announcement_emails,
        }
        return bool(mapping.get(notification_type, self.announcement_emails))
