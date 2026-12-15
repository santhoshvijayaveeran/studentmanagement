"""Tests for batch jobs and the shared announcement safeguards."""

from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from students.models import Fee, Student, User

from . import jobs
from .models import EmailLog, Notification, NotificationType
from .services import (
    AnnouncementError,
    email_is_allowed,
    retry_failed_email,
    send_announcement,
)


def _student(username, email, roll_number):
    user = User.objects.create_user(
        username=username, email=email, password='Pass!23456', role='student'
    )
    return Student.objects.create(
        user=user,
        name=f'{username.title()} Student',
        roll_number=roll_number,
        email=email,
        phone='1234567890',
        department='cse',
        date_of_birth='2000-01-01',
        enrollment_year=2023,
    )


class RetryAndRecoveryTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_manual_retry_resets_attempt_budget(self):
        log = EmailLog.objects.create(
            recipient_email='retry@example.edu',
            subject='Retry me',
            template_name='notifications/emails/student_notification.html',
            status=EmailLog.Status.FAILED,
            attempts=5,
            error_message='temporary failure',
        )
        self.assertTrue(retry_failed_email(log))
        log.refresh_from_db()
        self.assertEqual(log.status, EmailLog.Status.SENT)
        self.assertEqual(log.attempts, 1)

    def test_reaper_recovers_stuck_processing_logs(self):
        log = EmailLog.objects.create(
            recipient_email='stuck@example.edu',
            subject='Stuck email',
            template_name='notifications/emails/student_notification.html',
            status=EmailLog.Status.PROCESSING,
            attempts=1,
        )
        EmailLog.objects.filter(pk=log.pk).update(
            updated_at=timezone.now() - timedelta(hours=2)
        )
        result = jobs.reap_stuck_email_logs()
        self.assertEqual(result['recovered'], 1)
        log.refresh_from_db()
        self.assertEqual(log.status, EmailLog.Status.SENT)

    def test_inactive_users_receive_account_lifecycle_email(self):
        user = User.objects.create_user(
            username='pending_user',
            email='pending@example.edu',
            password='Pass!23456',
            role='faculty',
            is_active=False,
            approval_status='pending',
        )
        self.assertTrue(email_is_allowed(user, NotificationType.ACCOUNT))
        self.assertFalse(email_is_allowed(user, NotificationType.ANNOUNCEMENT))


class FeeReminderJobTests(TestCase):
    def setUp(self):
        cache.clear()
        self.student = _student('fee_student', 'fee@example.edu', 'FEE001')

    def test_fee_reminder_job_sends_once(self):
        fee = Fee.objects.create(
            student=self.student,
            fee_type='tuition',
            amount=1000,
            paid_amount=0,
            payment_status='pending',
            due_date=timezone.localdate() + timedelta(days=30),
            semester=3,
            year=2026,
        )
        # Move the due date without firing the post_save signal, so the test
        # proves the scheduled job (not the save hook) sends the reminder.
        Fee.objects.filter(pk=fee.pk).update(
            due_date=timezone.localdate() + timedelta(days=3)
        )
        Notification.objects.filter(
            recipient=self.student.user, notification_type=NotificationType.FEE
        ).delete()

        first = jobs.send_fee_reminders()
        self.assertEqual(first['queued'], 1)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.student.user,
                notification_type=NotificationType.FEE,
            ).count(),
            1,
        )

        second = jobs.send_fee_reminders()
        self.assertEqual(second['queued'], 1)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.student.user,
                notification_type=NotificationType.FEE,
            ).count(),
            1,
        )


class AnnouncementSafeguardTests(TestCase):
    def setUp(self):
        cache.clear()
        self.principal = User.objects.create_user(
            username='announcer',
            email='announcer@example.edu',
            password='Pass!23456',
            role='principal',
        )
        self.student_one = _student('ann_one', 'ann1@example.edu', 'ANN001')
        self.student_two = _student('ann_two', 'ann2@example.edu', 'ANN002')

    @override_settings(NOTIFICATIONS_MAX_BULK_RECIPIENTS=1)
    def test_recipient_cap_is_enforced(self):
        with self.assertRaises(AnnouncementError) as raised:
            send_announcement(
                self.principal,
                title='Campus notice',
                message='Hello',
                roles=['student'],
            )
        self.assertEqual(raised.exception.code, 'too_many_recipients')

    @override_settings(NOTIFICATIONS_ANNOUNCEMENT_RATE_LIMIT=1)
    def test_rate_limit_is_shared_by_all_callers(self):
        send_announcement(
            self.principal,
            title='First notice',
            message='Hello',
            roles=['student'],
            send_email=False,
        )
        with self.assertRaises(AnnouncementError) as raised:
            send_announcement(
                self.principal,
                title='Second notice',
                message='Hello again',
                roles=['student'],
                send_email=False,
            )
        self.assertEqual(raised.exception.code, 'rate_limited')

    def test_empty_recipient_selection_is_rejected(self):
        with self.assertRaises(AnnouncementError) as raised:
            send_announcement(
                self.principal, title='Nobody', message='Hello', roles=[],
            )
        self.assertEqual(raised.exception.code, 'no_recipients')
