"""Integration tests for the native Django Nexus ERP console."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from erp import services
from students.models import (
    Course,
    Department,
    Enrollment,
    Faculty,
    Fee,
    Grade,
    Payment,
    Student,
    User,
)


class ERPBaseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.create(code='CS', name='Computer Science')
        cls.admin = User.objects.create_user(
            username='admin1', password='pass12345', role='admin', is_superuser=True,
        )
        cls.faculty_user = User.objects.create_user(
            username='fac1', password='pass12345', role='faculty',
            first_name='Ada', last_name='Lovelace',
        )
        cls.faculty = Faculty.objects.create(
            user=cls.faculty_user, employee_id='FAC-1', department='cse',
        )
        cls.student_user = User.objects.create_user(
            username='stu1', password='pass12345', role='student',
            first_name='Grace', last_name='Hopper',
        )
        cls.student = Student.objects.create(
            user=cls.student_user, name='Grace Hopper', roll_number='STU-001',
            email='grace@example.com', phone='555-0100', department='cse',
            date_of_birth=date(2002, 1, 1), enrollment_year=2024,
            current_year=2, current_term=3,
        )
        cls.other_student = Student.objects.create(
            name='Alan Turing', roll_number='STU-002', email='alan@example.com',
            phone='555-0101', department='cse', date_of_birth=date(2001, 5, 1),
            enrollment_year=2024,
        )
        cls.course = Course.objects.create(
            code='CS101', name='Intro to Computing', department=cls.department,
            instructor=cls.faculty, semester=1, credits=3, capacity=40,
        )
        cls.enrollment = Enrollment.objects.create(
            student=cls.student, course=cls.course, status='enrolled',
            semester_year=2024,
        )
        cls.grade = Grade.objects.create(
            enrollment=cls.enrollment, internal_marks=40, external_marks=50,
        )
        cls.fee = Fee.objects.create(
            student=cls.student, fee_type='tuition', amount=Decimal('1000.00'),
            due_date=date.today() + timedelta(days=10), semester=3, year=2024,
        )

    def login_as(self, user):
        self.client.force_login(user)


class AuthenticationTests(ERPBaseTestCase):
    def test_unauthenticated_requests_are_denied(self):
        response = self.client.get(reverse('erp_students'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('erp_login'), response['Location'])

    def test_login_page_renders(self):
        response = self.client.get(reverse('erp_login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Console Sign In')

    def test_permission_matrix_exposed_to_admin(self):
        self.login_as(self.admin)
        response = self.client.get(reverse('erp_dashboard'))
        self.assertEqual(response.status_code, 200)
        matrix = response.context['permissions']
        self.assertTrue(matrix['students'])
        self.assertIn('create', matrix['students'])


class RBACTests(ERPBaseTestCase):
    def test_student_cannot_create_students(self):
        self.login_as(self.student_user)
        response = self.client.post(reverse('erp_student_create'), {
            'name': 'New Person', 'roll_number': 'STU-999', 'email': 'n@example.com',
            'phone': '1', 'department': 'cse', 'date_of_birth': '2000-01-01',
            'current_year': 1, 'current_term': 1, 'status': 'active',
        })
        self.assertEqual(response.status_code, 403)

    def test_faculty_cannot_access_finance(self):
        self.login_as(self.faculty_user)
        response = self.client.get(reverse('erp_fees'))
        self.assertEqual(response.status_code, 403)

    def test_student_only_sees_own_record(self):
        self.login_as(self.student_user)
        response = self.client.get(reverse('erp_students'))
        self.assertEqual(response.status_code, 200)
        students = list(response.context['students'])
        self.assertEqual([row.roll_number for row in students], ['STU-001'])

    def test_faculty_sees_only_own_course_grades(self):
        other_user = User.objects.create_user(
            username='fac2', password='pass12345', role='faculty',
        )
        other_faculty = Faculty.objects.create(
            user=other_user, employee_id='FAC-2', department='cse',
        )
        other_course = Course.objects.create(
            code='CS102', name='Other', department=self.department,
            instructor=other_faculty, semester=1, credits=3, capacity=40,
        )
        other_enrollment = Enrollment.objects.create(
            student=self.other_student, course=other_course, status='enrolled',
            semester_year=2024,
        )
        Grade.objects.create(enrollment=other_enrollment, internal_marks=10, external_marks=10)
        self.login_as(self.faculty_user)
        response = self.client.get(reverse('erp_grades'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].paginator.count, 1)


class FeeWorkflowTests(ERPBaseTestCase):
    def test_record_payment_updates_invoice(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('erp_invoice_pay', args=[self.fee.id]), {
            'amount': '400.00', 'method': 'card', 'reference': 'TXN-1',
        })
        self.assertEqual(response.status_code, 302)
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.paid_amount, Decimal('400.00'))
        self.assertEqual(self.fee.payment_status, 'partial')
        self.assertEqual(Payment.objects.filter(fee=self.fee).count(), 1)

    def test_full_payment_clears_invoice(self):
        self.login_as(self.admin)
        self.client.post(reverse('erp_invoice_pay', args=[self.fee.id]), {
            'amount': '1000.00', 'method': 'cash',
        })
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.payment_status, 'paid')

    def test_fee_stats_expose_scholarship_metrics(self):
        stats = services.fee_statistics()
        for key in ('billed', 'collected', 'collection_rate', 'impacted_students',
                    'scholarship_total', 'scholarship_count'):
            self.assertIn(key, stats)
        self.login_as(self.admin)
        response = self.client.get(reverse('erp_fees'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('composition', response.context['stats'])


class GradeWorkflowTests(ERPBaseTestCase):
    def test_component_marks_recalculate_grade(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('erp_grade_edit', args=[self.grade.id]), {
            'assignment_marks': '18.0', 'midterm_marks': '27.0',
            'lab_marks': '18.0', 'final_marks': '27.0', 'remarks': '',
        })
        self.assertEqual(response.status_code, 302)
        self.grade.refresh_from_db()
        self.assertTrue(self.grade.use_components)
        self.assertEqual(self.grade.total_marks, 90)
        self.assertEqual(self.grade.grade, 'A+')

    def test_moderation_then_publish(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('erp_grades_moderate'), {
            'ids': [self.grade.id], 'decision': 'verified',
        })
        self.assertEqual(response.status_code, 302)
        response = self.client.post(reverse('erp_grades_publish'), {})
        self.assertEqual(response.status_code, 302)
        self.grade.refresh_from_db()
        self.assertTrue(self.grade.released)

    def test_grade_stats_expose_dashboard_fields(self):
        stats = services.grade_statistics()
        for key in ('honor_roll', 'honor_roll_percentage', 'probation',
                    'submission_rate', 'distribution'):
            self.assertIn(key, stats)
        self.login_as(self.admin)
        response = self.client.get(reverse('erp_grades'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('department_gpa', response.context['stats'])


class DashboardAndExportTests(ERPBaseTestCase):
    def test_dashboard_overview_shape(self):
        self.login_as(self.admin)
        response = self.client.get(reverse('erp_dashboard'))
        self.assertEqual(response.status_code, 200)
        overview = response.context['overview']
        for key in ('summary', 'departments', 'at_risk', 'upcoming_exams', 'activity'):
            self.assertIn(key, overview)

    def test_course_export_returns_csv(self):
        self.login_as(self.admin)
        response = self.client.get(reverse('erp_course_export'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/csv', response['Content-Type'])

    def test_department_counts_reconcile_legacy_codes(self):
        result = next(row for row in services.department_gpa() if row['code'] == 'CS')
        self.assertEqual(result['student_count'], 2)


class DepartmentNormalisationTests(ERPBaseTestCase):
    def test_create_student_accepts_registry_department_code(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('erp_student_create'), {
            'name': 'Katherine Johnson', 'roll_number': 'STU-003',
            'email': 'kj@example.com', 'phone': '555-0102',
            'department': 'CS', 'date_of_birth': '2000-01-01',
            'current_year': 1, 'current_term': 1, 'status': 'active',
        })
        self.assertEqual(response.status_code, 302, response.content)
        self.assertEqual(Student.objects.get(roll_number='STU-003').department, 'cse')

    def test_create_faculty_accepts_registry_department_code(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('erp_faculty_create'), {
            'name': 'Margaret Hamilton', 'employee_id': 'FAC-2',
            'email': 'mh@example.com', 'department': 'ME',
            'designation': 'lecturer', 'employment_type': 'full_time',
        })
        self.assertEqual(response.status_code, 302, response.content)
        self.assertEqual(Faculty.objects.get(employee_id='FAC-2').department, 'me')
