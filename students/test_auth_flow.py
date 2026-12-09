"""Tests for password recovery and staff account approval."""

from __future__ import annotations

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from notifications.models import Notification, NotificationType

from .models import User


class PasswordResetFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='reset_user',
            email='reset@example.edu',
            password='OldPass!2345',
            first_name='Reset',
            last_name='User',
            role='student',
        )

    def _reset_confirm_url(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        return reverse(
            'password_reset_confirm', kwargs={'uidb64': uid, 'token': token}
        )

    def test_reset_request_sends_one_email(self):
        response = self.client.post(
            reverse('password_reset'), {'email': 'reset@example.edu'}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/reset/', mail.outbox[0].body)

    def test_reset_request_for_unknown_email_sends_nothing(self):
        response = self.client.post(
            reverse('password_reset'), {'email': 'nobody@example.edu'}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_request_is_rate_limited(self):
        for _ in range(5):
            self.client.post(
                reverse('password_reset'), {'email': 'reset@example.edu'}
            )
        response = self.client.post(
            reverse('password_reset'), {'email': 'reset@example.edu'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Too many password reset requests')
        self.assertEqual(len(mail.outbox), 5)

    def test_confirmed_reset_changes_password_and_sends_security_notice(self):
        start = self.client.get(self._reset_confirm_url())
        self.assertEqual(start.status_code, 302)
        set_password_url = start.url
        self.assertIn('set-password', set_password_url)

        response = self.client.post(
            set_password_url,
            {'new_password1': 'NewPass!2345', 'new_password2': 'NewPass!2345'},
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPass!2345'))
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user,
                notification_type=NotificationType.SECURITY,
            ).exists()
        )

    def test_password_change_sends_security_notice(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('password_change'),
            {
                'old_password': 'OldPass!2345',
                'new_password1': 'Changed!2345',
                'new_password2': 'Changed!2345',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Changed!2345'))
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user,
                notification_type=NotificationType.SECURITY,
            ).exists()
        )


class StaffApprovalFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.principal = User.objects.create_user(
            username='principal_user',
            email='principal@example.edu',
            password='Pass!23456',
            role='principal',
            is_staff=True,
        )

    def _register_faculty(self):
        return self.client.post(
            reverse('register'),
            {
                'username': 'new_faculty',
                'email': 'faculty@example.edu',
                'first_name': 'New',
                'last_name': 'Faculty',
                'phone': '9876543210',
                'department': 'cse',
                'role': 'faculty',
                'password1': 'Zx9$mQ2vL7#k',
                'password2': 'Zx9$mQ2vL7#k',
            },
        )

    def test_faculty_signup_is_pending_and_cannot_log_in(self):
        response = self._register_faculty()
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='new_faculty')
        self.assertEqual(user.approval_status, 'pending')
        self.assertFalse(user.is_active)
        self.assertNotIn('_auth_user_id', self.client.session)

        login_response = self.client.post(
            reverse('login'),
            {'username': 'new_faculty', 'password': 'Zx9$mQ2vL7#k'},
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_principal_approval_activates_account_and_notifies(self):
        self._register_faculty()
        user = User.objects.get(username='new_faculty')
        self.client.force_login(self.principal)

        response = self.client.post(reverse('approve_user', args=[user.pk]))
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.approval_status, 'approved')
        self.assertTrue(user.is_active)
        self.assertTrue(
            Notification.objects.filter(
                recipient=user, title__icontains='approved'
            ).exists()
        )

    def test_principal_rejection_keeps_account_inactive(self):
        self._register_faculty()
        user = User.objects.get(username='new_faculty')
        self.client.force_login(self.principal)

        response = self.client.post(
            reverse('reject_user', args=[user.pk]),
            {'reason': 'Unable to verify employment.'},
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.approval_status, 'rejected')
        self.assertFalse(user.is_active)
        self.assertTrue(
            Notification.objects.filter(
                recipient=user, title__icontains='not approved'
            ).exists()
        )

    def test_student_signup_still_activates_immediately(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'new_student',
                'email': 'student@example.edu',
                'first_name': 'New',
                'last_name': 'Student',
                'phone': '9876543210',
                'department': 'cse',
                'role': 'student',
                'password1': 'Zx9$mQ2vL7#k',
                'password2': 'Zx9$mQ2vL7#k',
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='new_student')
        self.assertEqual(user.approval_status, 'approved')
        self.assertTrue(user.is_active)
        self.assertIn('_auth_user_id', self.client.session)
