"""Automated tests for the notification app."""

from datetime import date, time, timedelta

from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from students.models import (
    Course,
    Department,
    Enrollment,
    Exam,
    Grade,
    LeaveRequest,
    Student,
    User,
)

from . import events
from .models import EmailLog, EmailPreference, Notification, NotificationType
from .services import (
    create_notification,
    notify_user,
    queue_email,
    send_html_email,
    send_notification,
)
from .tasks import send_notification_email


TEST_SETTINGS = {
    'EMAIL_BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    'NOTIFICATIONS_ASYNC_EMAIL': False,
    'DEFAULT_FROM_EMAIL': 'noreply@test.edu',
}


@override_settings(**TEST_SETTINGS)
class NotificationModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='modeluser', password='pass123', email='model@test.edu',
            role='student',
        )

    def test_notification_creation_and_read_state(self):
        notification = Notification.objects.create(
            recipient=self.user,
            title='Hello',
            message='World',
            notification_type=NotificationType.ACCOUNT,
        )
        self.assertFalse(notification.is_read)
        notification.mark_as_read()
        self.assertTrue(notification.is_read)
        self.assertEqual(notification.subject, 'Hello')

    def test_email_preference_defaults_and_security_bypass(self):
        prefs = EmailPreference.objects.create(user=self.user)
        self.assertTrue(prefs.account_emails)
        self.assertTrue(prefs.allows(NotificationType.SECURITY))
        prefs.account_emails = False
        prefs.save()
        self.assertFalse(prefs.allows(NotificationType.ACCOUNT))

    def test_email_log_defaults(self):
        log = EmailLog.objects.create(
            recipient_email='model@test.edu',
            subject='Test',
            template_name='notifications/emails/welcome.html',
        )
        self.assertEqual(log.status, EmailLog.Status.PENDING)
        self.assertEqual(log.attempts, 0)


@override_settings(**TEST_SETTINGS)
class NotificationServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='serviceuser', password='pass123', email='service@test.edu',
            role='student', first_name='Service', last_name='User',
        )

    def test_send_notification_creates_log_and_sends_email(self):
        notification = send_notification(
            self.user, 'Welcome', 'Welcome aboard', NotificationType.ACCOUNT,
            template_name='notifications/emails/welcome.html',
        )
        self.assertIsNotNone(notification.pk)
        log = EmailLog.objects.get(notification=notification)
        self.assertEqual(log.status, EmailLog.Status.SENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Welcome aboard', mail.outbox[0].body)

    def test_duplicate_event_does_not_create_or_send_twice(self):
        first, created = create_notification(
            self.user, 'Duplicate', 'One', NotificationType.ACCOUNT,
            deduplication_key='dup-1',
        )
        second, created_again = create_notification(
            self.user, 'Duplicate', 'Two', NotificationType.ACCOUNT,
            deduplication_key='dup-1',
        )
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Notification.objects.filter(recipient=self.user).count(), 1)

    def test_invalid_email_is_not_queued(self):
        self.user.email = 'not-an-email'
        self.user.save(update_fields=['email'])
        notification, _ = create_notification(
            self.user, 'Invalid', 'No email', NotificationType.ACCOUNT
        )
        self.assertIsNone(queue_email(notification))
        self.assertFalse(EmailLog.objects.filter(notification=notification).exists())

    def test_disabled_preference_skips_email_but_keeps_notification(self):
        prefs = EmailPreference.objects.create(user=self.user, account_emails=False)
        notify_user(self.user, 'Pref', 'Disabled', NotificationType.ACCOUNT)
        self.assertTrue(Notification.objects.filter(recipient=self.user).exists())
        self.assertFalse(EmailLog.objects.exists())
        prefs.refresh_from_db()

    def test_notify_user_uses_html_template(self):
        notify_user(
            self.user, 'HTML Mail', 'Hello HTML', NotificationType.ANNOUNCEMENT,
            template_name='notifications/emails/announcement.html',
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(mail.outbox[0].alternatives)
        self.assertIn('<!DOCTYPE html>', mail.outbox[0].alternatives[0][0])


@override_settings(**TEST_SETTINGS)
class EmailTaskTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='taskuser', password='pass123', email='task@test.edu',
            role='student',
        )

    def _make_log(self):
        notification, _ = create_notification(
            self.user, 'Task', 'Task body', NotificationType.ACCOUNT
        )
        return EmailLog.objects.create(
            notification=notification,
            recipient_email=self.user.email,
            subject=notification.title,
            template_name='notifications/emails/welcome.html',
            context_data={
                'recipient_name': 'Task User',
                'title': 'Task',
                'message': 'Task body',
                'institution_name': 'Test University',
                'support_email': 'support@test.edu',
                'current_year': 2026,
            },
        )

    def test_task_delivers_and_marks_log_sent(self):
        log = self._make_log()
        send_notification_email.apply(args=[str(log.pk)])
        log.refresh_from_db()
        self.assertEqual(log.status, EmailLog.Status.SENT)
        self.assertEqual(log.attempts, 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_task_is_idempotent_for_already_sent_log(self):
        log = self._make_log()
        send_notification_email.apply(args=[str(log.pk)])
        send_notification_email.apply(args=[str(log.pk)])
        self.assertEqual(len(mail.outbox), 1)

    def test_send_html_email_helper(self):
        log = self._make_log()
        log.mark_processing()
        self.assertTrue(send_html_email(log))
        self.assertEqual(len(mail.outbox), 1)


@override_settings(**TEST_SETTINGS)
class NotificationAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='api_student', password='pass123', email='api@test.edu',
            role='student',
        )
        self.other = User.objects.create_user(
            username='api_other', password='pass123', email='other@test.edu',
            role='student',
        )
        self.principal = User.objects.create_user(
            username='api_principal', password='pass123', email='principal@test.edu',
            role='principal',
        )
        self.client = APIClient()

    def test_authentication_required(self):
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 403)

    def test_list_only_own_notifications(self):
        Notification.objects.create(
            recipient=self.user, title='Mine', message='Mine', notification_type='ACCOUNT'
        )
        Notification.objects.create(
            recipient=self.other, title='Theirs', message='Theirs', notification_type='ACCOUNT'
        )
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200)
        titles = [item['title'] for item in response.data['results']]
        self.assertEqual(titles, ['Mine'])

    def test_detail_of_another_user_is_not_found(self):
        notification = Notification.objects.create(
            recipient=self.other, title='Private', message='Private', notification_type='ACCOUNT'
        )
        self.client.force_authenticate(self.user)
        response = self.client.get(f'/api/notifications/{notification.pk}/')
        self.assertEqual(response.status_code, 404)

    def test_mark_read_and_unread_count(self):
        notification = Notification.objects.create(
            recipient=self.user, title='Read me', message='x', notification_type='ACCOUNT'
        )
        self.client.force_authenticate(self.user)
        count = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(count.data['unread_count'], 1)
        response = self.client.patch(f'/api/notifications/{notification.pk}/read/')
        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_mark_all_read(self):
        for _ in range(3):
            Notification.objects.create(
                recipient=self.user, title='x', message='x', notification_type='ACCOUNT'
            )
        self.client.force_authenticate(self.user)
        response = self.client.post('/api/notifications/mark-all-read/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['updated'], 3)

    def test_preferences_get_and_patch(self):
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/notifications/preferences/')
        self.assertEqual(response.status_code, 200)
        response = self.client.patch(
            '/api/notifications/preferences/', {'fee_emails': False}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['fee_emails'])

    def test_email_history_only_own(self):
        notify_user(self.user, 'History', 'Body', NotificationType.ACCOUNT)
        notify_user(self.other, 'Other history', 'Body', NotificationType.ACCOUNT)
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/notifications/email-history/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['results']), 1)
        self.assertNotIn('context_data', response.data['results'][0])

    def test_student_cannot_access_admin_logs(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(
            self.client.get('/api/notifications/admin/email-logs/').status_code, 403
        )

    def test_principal_can_access_admin_logs(self):
        self.client.force_authenticate(self.principal)
        self.assertEqual(
            self.client.get('/api/notifications/admin/email-logs/').status_code, 200
        )

    def test_student_cannot_send_announcement(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            '/api/notifications/admin/send-announcement/',
            {'title': 'x', 'message': 'y', 'roles': ['student']},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_principal_can_send_announcement(self):
        self.client.force_authenticate(self.principal)
        response = self.client.post(
            '/api/notifications/admin/send-announcement/',
            {'title': 'Notice', 'message': 'Hello', 'roles': ['student'], 'send_email': False},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Notification.objects.filter(recipient=self.user, title='Notice').exists())

    def test_html_notification_center_pages(self):
        self.assertTrue(self.client.login(username='api_student', password='pass123'))
        self.assertEqual(self.client.get('/notifications/').status_code, 200)
        self.assertEqual(self.client.get('/notifications/preferences/').status_code, 200)
        self.assertEqual(self.client.get('/notifications/admin/email-logs/').status_code, 403)

    def test_principal_html_administration_pages(self):
        self.assertTrue(self.client.login(username='api_principal', password='pass123'))
        self.assertEqual(self.client.get('/notifications/').status_code, 200)
        self.assertEqual(self.client.get('/notifications/admin/email-logs/').status_code, 200)
        self.assertEqual(self.client.get('/notifications/admin/send-announcement/').status_code, 200)

    def test_principal_can_retry_failed_email(self):
        log = EmailLog.objects.create(
            recipient_email=self.user.email,
            subject='Retry',
            template_name='notifications/emails/welcome.html',
            status=EmailLog.Status.FAILED,
            context_data={'message': 'x', 'recipient_name': 'User'},
        )
        self.client.force_authenticate(self.principal)
        response = self.client.post(f'/api/notifications/admin/retry/{log.pk}/')
        self.assertEqual(response.status_code, 202)
        log.refresh_from_db()
        self.assertEqual(log.status, EmailLog.Status.SENT)


@override_settings(**TEST_SETTINGS)
class EventHelperTests(TestCase):
    """Business-event helpers create the right notification and email."""

    def setUp(self):
        self.department = Department.objects.create(name='Computer Science', code='CSE')
        self.user = User.objects.create_user(
            username='event_student', password='pass123', email='event@test.edu',
            role='student', first_name='Event', last_name='Student',
        )
        self.student = Student.objects.create(
            user=self.user,
            name='Event Student',
            roll_number='EVT001',
            email='event@test.edu',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023,
        )
        self.course = Course.objects.create(
            code='CS301', name='Databases', credits=3, semester=3,
            department=self.department,
        )
        self.enrollment = Enrollment.objects.create(
            student=self.student, course=self.course, semester_year=2023,
            status='enrolled',
        )
        # The enrollment-created signal sends its own confirmation email during
        # setup; clear it so each test counts only the email it triggers.
        mail.outbox.clear()

    def test_welcome_user_creates_account_notification(self):
        events.welcome_user(self.user)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.ACCOUNT
            ).exists()
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_attendance_absent_is_deduplicated(self):
        events.attendance_absent(self.student, self.course, date(2026, 3, 2), 82.5)
        events.attendance_absent(self.student, self.course, date(2026, 3, 2), 82.5)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.ATTENDANCE
            ).count(),
            1,
        )

    def test_grade_release_signal_sends_once(self):
        grade = Grade.objects.create(
            enrollment=self.enrollment, internal_marks=30, external_marks=50,
            released=True,
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.EXAM
            ).exists()
        )
        grade.save()
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.EXAM
            ).count(),
            1,
        )

    def test_exam_created_notifies_enrolled_students(self):
        Exam.objects.create(
            course=self.course,
            exam_type='final',
            date=date(2026, 5, 10),
            start_time=time(9, 0),
            end_time=time(11, 0),
        )
        notification = Notification.objects.get(
            recipient=self.user, notification_type=NotificationType.EXAM
        )
        self.assertIn('CS301', notification.title)
        self.assertEqual(len(mail.outbox), 1)

    def test_leave_approval_signal_notifies_requester(self):
        LeaveRequest.objects.create(
            user=self.user,
            start_date=date(2026, 4, 1),
            end_date=date(2026, 4, 3),
            reason='Medical',
            status='approved',
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.LEAVE
            ).exists()
        )

    def test_security_email_ignores_disabled_preferences(self):
        # Enrollment setup may already have created a preference row.
        EmailPreference.objects.update_or_create(
            user=self.user,
            defaults={
                'account_emails': False,
                'academic_emails': False,
                'attendance_emails': False,
                'fee_emails': False,
                'announcement_emails': False,
            },
        )
        events.password_changed(self.user)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.SECURITY
            ).exists()
        )
        self.assertTrue(
            EmailLog.objects.filter(
                notification__recipient=self.user, status=EmailLog.Status.SENT
            ).exists()
        )

    def test_fee_reminder_and_payment_event(self):
        from students.models import Fee

        fee = Fee.objects.create(
            student=self.student, fee_type='tuition', amount=1000,
            paid_amount=0, payment_status='pending',
            due_date=date.today() + timedelta(days=3),
            semester=3, year=2026,
        )
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.user, notification_type=NotificationType.FEE
            ).count(),
            1,
        )
        fee.payment_status = 'paid'
        fee.paid_amount = 1000
        fee.payment_date = date.today()
        fee.save()
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user,
                notification_type=NotificationType.FEE,
                title__startswith='Fee payment confirmed',
            ).exists()
        )
