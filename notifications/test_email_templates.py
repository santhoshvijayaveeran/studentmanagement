"""Rendering and delivery tests for the five Sanza University email designs."""

from django.core import mail
from django.test import TestCase, override_settings
from django.template.loader import render_to_string

from students.models import User

from .models import EmailLog, NotificationType
from .services import notify_user


TEST_SETTINGS = {
    'EMAIL_BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    'NOTIFICATIONS_ASYNC_EMAIL': False,
    'DEFAULT_FROM_EMAIL': 'registrar@test.edu',
    'INSTITUTION_NAME': 'SANZA UNIVERSITY',
    'FRONTEND_BASE_URL': 'https://portal.sanza.test',
    'LOGIN_URL': '/students/login/',
}

SAMPLE_CONTEXT = {
    'recipient_name': 'Aarav Krishnan',
    'student_name': 'Aarav Krishnan',
    'faculty_name': 'Dr. Anitha Rajagopal',
    'title': 'Official University Communication',
    'subject': 'Official University Communication',
    'message': 'Please review the official details in this communication.',
    'notification_type': 'Official Communication',
    'notification_category': 'Official Communication',
    'notification_id': 'NTF-2026-0418',
    'notification_date': '14 December 2026',
    'application_id': 'SU-2026-ADM-08492',
    'programme_name': 'B.Tech. Computer Science & Engineering',
    'programme': 'B.Tech. Computer Science & Engineering',
    'department': 'School of Computing & Engineering',
    'academic_year': '2026–2027',
    'admission_status': 'Offered',
    'admission_deadline': '28 December 2026',
    'admission_confirmation_url': 'https://portal.sanza.test/admissions/confirm/',
    'important_deadline': '28 December 2026, 6:00 PM IST',
    'notification_message_body': 'Even semester course registration is now open.',
    'notification_portal_url': 'https://portal.sanza.test/notifications/',
    'register_number': '2310401189',
    'semester': 'Semester III',
    'examination_name': 'Nov/Dec 2026 End-Semester Examinations',
    'examination_date': '18 November 2026',
    'result_status': 'Published',
    'examination_portal_url': 'https://portal.sanza.test/examinations/',
    'reference_number': 'SU/REG/FAC/2026/089',
    'employee_id': 'EMP-SU-1042',
    'designation': 'Associate Professor',
    'issuing_authority': 'The Registrar, SANZA UNIVERSITY',
    'issue_date': '14 December 2026',
    'official_document_url': 'https://portal.sanza.test/faculty/document/',
    'recipient_group': 'All Deans and Heads of Department',
    'circular_number': 'SU/ADMIN/CIR/2026/074',
    'reference_id': 'REF-88412-ADM',
    'issuing_department': 'Central Administration & Governance',
    'effective_date': '01 January 2027',
    'response_deadline': '05 January 2027',
    'circular_body_content': 'The annual institutional quality audit framework is promulgated.',
    'circular_document_url': 'https://portal.sanza.test/admin/circular/',
    'signatory_name': 'Dr. K. Natarajan',
    'signatory_role': 'Registrar',
    'institution_name': 'SANZA UNIVERSITY',
    'support_email': 'info@sanza.test',
    'website_url': 'https://www.sanza.test',
    'website_label': 'www.sanza.test',
    'site_url': 'https://portal.sanza.test',
    'logo_url': 'https://portal.sanza.test/static/notifications/img/sanza-university-emblem.png',
    'current_year': 2026,
    'preferences_url': 'https://portal.sanza.test/notifications/preferences/',
}

TEMPLATES = {
    'admission': (
        'notifications/emails/admission_offer.html',
        ['Aarav Krishnan', 'SU-2026-ADM-08492', 'CONFIRM YOUR ADMISSION'],
    ),
    'student': (
        'notifications/emails/student_notification.html',
        ['Aarav Krishnan', 'NTF-2026-0418', 'VIEW OFFICIAL NOTIFICATION'],
    ),
    'examination': (
        'notifications/emails/examination_results.html',
        ['2310401189', 'Nov/Dec 2026 End-Semester Examinations', 'ACCESS EXAMINATION PORTAL'],
    ),
    'faculty': (
        'notifications/emails/faculty_communication.html',
        ['Dr. Anitha Rajagopal', 'EMP-SU-1042', 'VIEW OFFICIAL DOCUMENT'],
    ),
    'administration': (
        'notifications/emails/administration_circular.html',
        ['SU/ADMIN/CIR/2026/074', 'REF-88412-ADM', 'VIEW OFFICIAL CIRCULAR'],
    ),
}


@override_settings(**TEST_SETTINGS)
class SanzaEmailDesignTests(TestCase):
    def test_all_five_templates_render_with_branding_and_dynamic_values(self):
        for key, (template_name, expected_values) in TEMPLATES.items():
            with self.subTest(template=key):
                html = render_to_string(template_name, SAMPLE_CONTEXT)
                self.assertIn('SANZA UNIVERSITY', html)
                self.assertIn('#102B4E', html)
                self.assertIn('#C5A45D', html)
                self.assertIn('@media only screen and (max-width: 620px)', html)
                self.assertIn('<!--[if mso]>', html)
                for value in expected_values:
                    self.assertIn(value, html)

    def test_templates_handle_missing_dynamic_values(self):
        for key, (template_name, _) in TEMPLATES.items():
            with self.subTest(template=key):
                html = render_to_string(template_name, {'message': 'Fallback body'})
                if key == 'admission':
                    self.assertIn('OFFICIAL ADMISSION OFFER', html)
                else:
                    self.assertIn('Fallback body', html)
                self.assertNotIn('{{', html)

    def test_all_five_templates_deliver_through_email_backend(self):
        user = User.objects.create_user(
            username='design_recipient',
            password='pass123',
            email='recipient@test.edu',
            role='student',
            first_name='Test',
            last_name='Recipient',
        )
        cases = [
            ('Admission offer', 'admission', NotificationType.ACCOUNT),
            ('Student notice', 'student', NotificationType.ANNOUNCEMENT),
            ('Examination result', 'examination', NotificationType.EXAM),
            ('Faculty communication', 'faculty', NotificationType.ANNOUNCEMENT),
            ('Administration circular', 'administration', NotificationType.ANNOUNCEMENT),
        ]
        for label, key, notification_type in cases:
            template_name, _ = TEMPLATES[key]
            notify_user(
                user,
                label,
                f'{label} body',
                notification_type,
                template_name=template_name,
                context=dict(SAMPLE_CONTEXT),
            )
            log = EmailLog.objects.filter(subject=label).latest('created_at')
            self.assertEqual(log.status, EmailLog.Status.SENT)
            self.assertEqual(log.recipient_email, 'recipient@test.edu')
            message = mail.outbox[-1]
            self.assertEqual(message.subject, label)
            self.assertEqual(message.from_email, 'registrar@test.edu')
            self.assertEqual(message.to, ['recipient@test.edu'])
            self.assertTrue(message.alternatives)
            html = message.alternatives[0][0]
            self.assertIn('SANZA UNIVERSITY', html)
            self.assertIn('<!DOCTYPE html', html)
