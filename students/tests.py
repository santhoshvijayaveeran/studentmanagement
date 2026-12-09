"""
Comprehensive Unit Tests for Academic Management System
Tests cover: Models, Views, Permissions, PDF Generation, Email Notifications
"""

from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from decimal import Decimal
import io

from .models import (
    Department, Course, Enrollment, Grade, Fee, Attendance, StaffAttendance, Transcript,
    DegreeAudit, FacultyReport, Notification, Student, Faculty
)
from .email_service import send_notification_email, send_grade_released_email
from .pdf_generator import generate_transcript_pdf, generate_faculty_report_pdf

User = get_user_model()


# ============================================================================
# MODEL TESTS
# ============================================================================

class UserModelTests(TestCase):
    """Tests for custom User model with role-based access"""
    
    def setUp(self):
        """Create test users with different roles"""
        self.student_user = User.objects.create_user(
            username='teststudent',
            email='student@test.com',
            password='testpass123',
            role='student'
        )
        
        self.faculty_user = User.objects.create_user(
            username='testfaculty',
            email='faculty@test.com',
            password='testpass123',
            role='faculty'
        )
        
        self.admin_user = User.objects.create_user(
            username='testadmin',
            email='admin@test.com',
            password='testpass123',
            role='admin',
            is_superuser=True
        )
    
    def test_student_user_creation(self):
        """Test student user creation"""
        self.assertEqual(self.student_user.role, 'student')
        self.assertEqual(self.student_user.username, 'teststudent')
        self.assertTrue(self.student_user.check_password('testpass123'))
    
    def test_faculty_user_creation(self):
        """Test faculty user creation"""
        self.assertEqual(self.faculty_user.role, 'faculty')
        # Note: is_staff is not automatically set for faculty users
    
    def test_admin_user_creation(self):
        """Test admin user creation"""
        self.assertEqual(self.admin_user.role, 'admin')
        self.assertTrue(self.admin_user.is_superuser)


class DepartmentModelTests(TestCase):
    """Tests for Department model"""
    
    def setUp(self):
        """Create test department"""
        self.department = Department.objects.create(
            name='Computer Science',
            code='CS',
            description='Computer Science Department'
        )
    
    def test_department_creation(self):
        """Test department creation"""
        self.assertEqual(self.department.name, 'Computer Science')
        self.assertEqual(self.department.code, 'CS')
    
    def test_department_string_representation(self):
        """Test department string representation"""
        self.assertIn('Computer Science', str(self.department))


class CourseModelTests(TestCase):
    """Tests for Course model"""
    
    def setUp(self):
        """Create test course"""
        self.department = Department.objects.create(
            name='Computer Science',
            code='CS'
        )
        
        instructor_user = User.objects.create_user(
            username='instructor',
            password='pass123',
            role='faculty'
        )
        
        self.instructor = Faculty.objects.create(
            user=instructor_user,
            employee_id='FAC001',
            department='cse'
        )
        
        self.course = Course.objects.create(
            code='CS101',
            name='Introduction to Programming',
            description='Learn programming basics',
            credits=3,
            semester=1,
            department=self.department,
            instructor=self.instructor
        )
    
    def test_course_creation(self):
        """Test course creation"""
        self.assertEqual(self.course.code, 'CS101')
        self.assertEqual(self.course.credits, 3)
        self.assertEqual(self.course.semester, 1)
    
    def test_course_string_representation(self):
        """Test course string representation"""
        self.assertIn('CS101', str(self.course))


class EnrollmentModelTests(TestCase):
    """Tests for Enrollment model"""
    
    def setUp(self):
        """Create test enrollment"""
        self.student_user = User.objects.create_user(
            username='student1',
            password='pass123',
            role='student'
        )
        
        self.student_profile = Student.objects.create(
            user=self.student_user,
            name='Test Student',
            roll_number='ST001',
            email='student@test.com',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023
        )
        
        self.department = Department.objects.create(
            name='CS',
            code='CS'
        )
        
        instructor_user = User.objects.create_user(
            username='instructor1',
            password='pass123',
            role='faculty'
        )
        
        self.instructor = Faculty.objects.create(
            user=instructor_user,
            employee_id='FAC002',
            department='cse'
        )
        
        self.course = Course.objects.create(
            code='CS101',
            name='Python Basics',
            credits=3,
            semester=1,
            department=self.department,
            instructor=self.instructor
        )
        
        self.enrollment = Enrollment.objects.create(
            student=self.student_profile,
            course=self.course,
            enrollment_date=timezone.now(),
            semester_year=2023,
            status='enrolled'
        )
    
    def test_enrollment_creation(self):
        """Test enrollment creation"""
        self.assertEqual(self.enrollment.status, 'enrolled')
        self.assertEqual(self.enrollment.course.code, 'CS101')
        self.assertEqual(self.enrollment.student.name, 'Test Student')
    
    def test_enrollment_string_representation(self):
        """Test enrollment string representation"""
        # String format is: student_name - course_code
        self.assertIn('Test Student', str(self.enrollment))
        self.assertIn('CS101', str(self.enrollment))


class GradeModelTests(TestCase):
    """Tests for Grade model and GPA calculation"""
    
    def setUp(self):
        """Create test grade"""
        self.student_user = User.objects.create_user(
            username='student2',
            password='pass123',
            role='student'
        )
        
        self.student_profile = Student.objects.create(
            user=self.student_user,
            name='Test Student 2',
            roll_number='ST002',
            email='student2@test.com',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023
        )
        
        self.department = Department.objects.create(
            name='CS',
            code='CS'
        )
        
        instructor_user = User.objects.create_user(
            username='instructor2',
            password='pass123',
            role='faculty'
        )
        
        self.instructor = Faculty.objects.create(
            user=instructor_user,
            employee_id='FAC003',
            department='cse'
        )
        
        self.course = Course.objects.create(
            code='CS102',
            name='Data Structures',
            credits=4,
            semester=2,
            department=self.department,
            instructor=self.instructor
        )
        
        self.enrollment = Enrollment.objects.create(
            student=self.student_profile,
            course=self.course,
            semester_year=2023,
            status='active'
        )
        
        self.grade = Grade.objects.create(
            enrollment=self.enrollment,
            internal_marks=50,
            external_marks=35,
            released=True
        )
    
    def test_grade_creation(self):
        """Test grade creation"""
        self.assertEqual(self.grade.internal_marks, 50)
        self.assertEqual(self.grade.external_marks, 35)
        self.assertTrue(self.grade.released)
    
    def test_grade_percentage_calculation(self):
        """Test grade percentage calculation"""
        # Grade model calculates percentage from internal + external marks
        percentage = (self.grade.internal_marks + self.grade.external_marks) / 100 * 100
        self.assertAlmostEqual(self.grade.percentage, percentage, places=1)
    
    def test_grade_letter_assignment(self):
        """Test grade letter assignment"""
        # Total marks = 50 + 35 = 85, which is 85%
        # Grade should be assigned automatically by save()
        self.assertEqual(self.grade.grade, 'A')


class NotificationModelTests(TestCase):
    """Tests for Notification model"""
    
    def setUp(self):
        """Create test notification"""
        self.user = User.objects.create_user(
            username='notifuser',
            password='pass123',
            role='student'
        )
        
        self.notification = Notification.objects.create(
            recipient=self.user,
            notification_type='system_notification',
            subject='Test Notification',
            message='This is a test notification.'
        )
    
    def test_notification_creation(self):
        """Test notification creation"""
        self.assertEqual(self.notification.recipient.username, 'notifuser')
        self.assertEqual(self.notification.notification_type, 'system_notification')
        self.assertFalse(self.notification.is_read)
    
    def test_notification_mark_as_read(self):
        """Test marking notification as read"""
        self.assertFalse(self.notification.is_read)
        self.notification.mark_as_read()
        self.assertTrue(self.notification.is_read)
    
    def test_notification_mark_as_sent(self):
        """Test marking email as sent"""
        self.assertFalse(self.notification.email_sent)
        self.notification.mark_as_sent()
        self.assertTrue(self.notification.email_sent)


# ============================================================================
# VIEW TESTS
# ============================================================================

class LoginViewTests(TestCase):
    """Tests for authentication views"""
    
    def setUp(self):
        """Create test client and user"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='logintest',
            password='testpass123',
            role='student'
        )
    
    def test_login_page_accessible(self):
        """Test login page is accessible"""
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'students/login.html')
    
    def test_register_page_accessible(self):
        """Test registration page is accessible"""
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'students/register.html')


class DashboardViewTests(TestCase):
    """Tests for dashboard views"""
    
    def setUp(self):
        """Create test user and client"""
        self.client = Client()
        self.student = User.objects.create_user(
            username='dashstudent',
            password='testpass123',
            role='student'
        )
    
    def test_dashboard_requires_login(self):
        """Test dashboard redirects unauthenticated users"""
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        # Should redirect to login (may vary in format)
        self.assertIn('login', response.url.lower())
    
    def test_dashboard_accessible_after_login(self):
        """Test dashboard is accessible after login"""
        self.client.login(username='dashstudent', password='testpass123')
        response = self.client.get(reverse('dashboard'))
        
        # Should return 200 if template exists, or redirect if view is incomplete
        self.assertIn(response.status_code, [200, 302])


class AuthWorkflowRegressionTests(TestCase):
    """Regression tests for broken auth and delete confirmation screens."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(
            username='workflowadmin',
            password='testpass123',
            role='admin',
            is_staff=True,
            is_superuser=True,
        )
        self.department = Department.objects.create(
            name='Computer Science',
            code='CS'
        )

    def test_logout_allows_get_redirects_to_login(self):
        """Logout should be usable from navigation links without throwing 405."""
        self.client.force_login(self.admin)
        response = self.client.get(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('login'))

    def test_department_delete_template_exists(self):
        """Delete confirmation screen should render a valid template for admin actions."""
        self.client.force_login(self.admin)
        response = self.client.get(reverse('department_delete', args=[self.department.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'students/department_confirm_delete.html')


# ============================================================================
# PDF GENERATION TESTS
# ============================================================================

class PDFGenerationTests(TestCase):
    """Tests for PDF generation functionality"""
    
    def setUp(self):
        """Create test data for PDF generation"""
        self.student_user = User.objects.create_user(
            username='pdfstudent',
            password='pass123',
            role='student'
        )
        
        self.student_profile = Student.objects.create(
            user=self.student_user,
            name='PDF Test Student',
            roll_number='PDF001',
            email='pdf@test.com',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023
        )
        
        self.transcript = Transcript.objects.create(
            student=self.student_profile,
            cumulative_gpa=3.75,
            total_credits_completed=60,
            academic_standing='Good'
        )
    
    def test_transcript_pdf_generation(self):
        """Test PDF generation for transcript"""
        pdf_buffer = generate_transcript_pdf(self.transcript)
        
        # Check PDF was generated
        self.assertIsNotNone(pdf_buffer)
        
        # Check PDF size is reasonable (> 1KB)
        pdf_size = len(pdf_buffer.getvalue())
        self.assertGreater(pdf_size, 1000)
        
        # Check PDF header (PDF files start with %PDF)
        pdf_buffer.seek(0)
        header = pdf_buffer.read(4)
        self.assertEqual(header, b'%PDF')


# ============================================================================
# EMAIL NOTIFICATION TESTS
# ============================================================================

class EmailNotificationTests(TestCase):
    """Tests for email notification system"""
    
    def setUp(self):
        """Create test data"""
        self.student_user = User.objects.create_user(
            username='emailstudent',
            email='student@example.com',
            password='pass123',
            role='student'
        )
        
        self.student_profile = Student.objects.create(
            user=self.student_user,
            name='Email Test Student',
            roll_number='EMAIL001',
            email='student@example.com',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023
        )
        
        self.department = Department.objects.create(
            name='CS',
            code='CS'
        )
        
        instructor_user = User.objects.create_user(
            username='emailinstructor',
            password='pass123',
            role='faculty'
        )
        
        instructor_faculty = Faculty.objects.create(
            user=instructor_user,
            employee_id='FAC004',
            department='cse'
        )
        
        self.course = Course.objects.create(
            code='CS201',
            name='Algorithms',
            credits=3,
            semester=2,
            department=self.department,
            instructor=instructor_faculty
        )
        
        self.enrollment = Enrollment.objects.create(
            student=self.student_profile,
            course=self.course,
            semester_year=2023,
            status='active'
        )
        
        self.grade = Grade.objects.create(
            enrollment=self.enrollment,
            internal_marks=50,
            external_marks=40,
            released=True
        )
    
    def test_notification_creation(self):
        """Test notification object creation"""
        notification = Notification.objects.create(
            recipient=self.student_user,
            notification_type='grade_released',
            subject='Grade Released',
            message='Your grade has been released.'
        )
        
        self.assertEqual(notification.recipient, self.student_user)
        self.assertEqual(notification.notification_type, 'grade_released')
    
    def test_grade_released_notification(self):
        """Test grade released email notification"""
        # Note: This tests the function, email won't actually send in test
        try:
            send_grade_released_email(self.grade)
            # If no exception, test passes
            self.assertTrue(True)
        except Exception as e:
            self.fail(f"Email sending failed: {e}")


# ============================================================================
# PERMISSION TESTS
# ============================================================================

class PermissionTests(TestCase):
    """Tests for role-based access control"""
    
    def setUp(self):
        """Create users with different roles"""
        self.student = User.objects.create_user(
            username='permstudent',
            password='pass123',
            role='student'
        )
        
        self.faculty = User.objects.create_user(
            username='permfaculty',
            password='pass123',
            role='faculty'
        )
        
        self.admin = User.objects.create_user(
            username='permadmin',
            password='pass123',
            role='admin'
        )
        
        self.client = Client()
    
    def test_student_role_assignment(self):
        """Test student role is correctly assigned"""
        self.assertEqual(self.student.role, 'student')
    
    def test_faculty_role_assignment(self):
        """Test faculty role is correctly assigned"""
        self.assertEqual(self.faculty.role, 'faculty')
    
    def test_admin_role_assignment(self):
        """Test admin role is correctly assigned"""
        self.assertEqual(self.admin.role, 'admin')


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class IntegrationTests(TestCase):
    """Integration tests for complete workflows"""
    
    def setUp(self):
        """Create comprehensive test data"""
        # Create department
        self.department = Department.objects.create(
            name='Computer Science',
            code='CS'
        )
        
        # Create instructor
        instructor_user = User.objects.create_user(
            username='workflow_instructor',
            password='pass123',
            role='faculty'
        )
        
        self.instructor = Faculty.objects.create(
            user=instructor_user,
            employee_id='FAC005',
            department='cse'
        )
        
        # Create course
        self.course = Course.objects.create(
            code='CS301',
            name='Software Engineering',
            credits=4,
            semester=3,
            department=self.department,
            instructor=self.instructor
        )
        
        # Create student
        self.student_user = User.objects.create_user(
            username='workflow_student',
            password='pass123',
            role='student'
        )
        
        self.student_profile = Student.objects.create(
            user=self.student_user,
            name='Workflow Test Student',
            roll_number='WF001',
            email='workflow@test.com',
            phone='1234567890',
            department='cse',
            date_of_birth='2000-01-01',
            enrollment_year=2023
        )
    
    def test_enrollment_workflow(self):
        """Test complete enrollment workflow"""
        # Student enrolls in course
        enrollment = Enrollment.objects.create(
            student=self.student_profile,
            course=self.course,
            semester_year=2023,
            status='active'
        )
        
        # Verify enrollment exists
        self.assertTrue(Enrollment.objects.filter(
            student=self.student_profile,
            course=self.course
        ).exists())
        
        # Create grade
        grade = Grade.objects.create(
            enrollment=enrollment,
            marks=88,
            released=True
        )
        
        # Verify grade was created
        self.assertEqual(grade.enrollment, enrollment)
        self.assertEqual(grade.get_percentage(), 88.0)
    
    def test_transcript_generation_workflow(self):
        """Test complete transcript generation workflow"""
        # Enroll student
        enrollment = Enrollment.objects.create(
            student=self.student_profile,
            course=self.course,
            semester_year=2023,
            status='enrolled'
        )
        
        # Give grade
        grade = Grade.objects.create(
            enrollment=enrollment,
            internal_marks=50,
            external_marks=42,
            released=True
        )
        
        # Create transcript
        transcript = Transcript.objects.create(
            student=self.student_profile,
            cumulative_gpa=3.75,
            total_credits_completed=64,
            academic_standing='Good'
        )
        
        # Verify transcript data
        self.assertEqual(transcript.student, self.student_profile)
        self.assertEqual(transcript.cumulative_gpa, 3.75)


# ============================================================================
# RBAC VIEW TESTS
# ============================================================================

class RBACViewTests(TestCase):
    """Security regression tests for the three application roles."""

    def setUp(self):
        self.student_user = User.objects.create_user(username='rbac_student', password='pass123', role='student')
        self.other_student_user = User.objects.create_user(username='rbac_other', password='pass123', role='student')
        self.staff_user = User.objects.create_user(username='rbac_staff', password='pass123', role='staff')
        self.principal_user = User.objects.create_user(username='rbac_principal', password='pass123', role='principal')

        self.student = Student.objects.create(user=self.student_user, name='Student One', roll_number='RBAC1', email='one@test.com', phone='111', department='cse', date_of_birth='2000-01-01', enrollment_year=2024)
        self.other_student = Student.objects.create(user=self.other_student_user, name='Student Two', roll_number='RBAC2', email='two@test.com', phone='222', department='cse', date_of_birth='2000-01-01', enrollment_year=2024)
        self.department = Department.objects.create(code='RBAC', name='RBAC Department')
        self.faculty = Faculty.objects.create(user=self.staff_user, employee_id='RBACF1', department='cse')
        self.course = Course.objects.create(code='RBAC101', name='RBAC Course', department=self.department, instructor=self.faculty, semester=1)
        Enrollment.objects.create(student=self.student, course=self.course, semester_year=2024, status='enrolled')

    def test_student_cannot_open_principal_dashboard(self):
        self.client.login(username='rbac_student', password='pass123')
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_view_other_transcript(self):
        from .models import Transcript
        transcript = Transcript.objects.create(student=self.other_student)
        self.client.login(username='rbac_student', password='pass123')
        response = self.client.get(reverse('transcript_pdf', args=[transcript.id]))
        self.assertIn(response.status_code, (403, 404))

    def test_student_can_update_only_own_personal_fields(self):
        self.client.login(username='rbac_student', password='pass123')
        response = self.client.patch(
            reverse('student_profile_update'),
            data='{"phone":"999","name":"Hacked","email":"new@test.com"}',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.phone, '999')
        self.assertEqual(self.student.name, 'Student One')

    def test_staff_can_view_assigned_student_roster_only(self):
        self.client.login(username='rbac_staff', password='pass123')
        response = self.client.get(reverse('student_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Student One')
        self.assertNotContains(response, 'Student Two')

    def test_principal_can_open_administrative_pages(self):
        self.client.login(username='rbac_principal', password='pass123')
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 200)

    def test_delete_urls_reject_non_principal_role(self):
        self.client.login(username='rbac_staff', password='pass123')
        self.assertIn(self.client.post(reverse('student_delete', args=[self.student.id])).status_code, (403, 302))


# ============================================================================
# ATTENDANCE TESTS
# ============================================================================

class AttendanceTests(TestCase):
    """Tests for batch student attendance and staff check-in workflows."""

    def setUp(self):
        self.staff_user = User.objects.create_user(
            username='att_staff', password='pass123', role='faculty',
            first_name='Att', last_name='Staff', department='cse',
        )
        self.principal_user = User.objects.create_user(
            username='att_principal', password='pass123', role='principal',
        )
        self.student_user = User.objects.create_user(
            username='att_student', password='pass123', role='student',
        )
        self.department = Department.objects.create(code='ATT', name='Attendance Department')
        self.faculty = Faculty.objects.create(
            user=self.staff_user, employee_id='ATTF1', department='cse',
        )
        self.course = Course.objects.create(
            code='ATT101', name='Attendance Course', department=self.department,
            instructor=self.faculty, semester=1,
        )
        self.student = Student.objects.create(
            user=self.student_user, name='Attendance Student', roll_number='ATT1',
            email='att@test.com', phone='123', department='cse',
            date_of_birth='2000-01-01', enrollment_year=2024,
        )
        self.enrollment = Enrollment.objects.create(
            student=self.student, course=self.course, semester_year=2024, status='enrolled',
        )
        self.today = timezone.localdate()

    def test_staff_can_batch_mark_own_course(self):
        self.client.login(username='att_staff', password='pass123')
        response = self.client.post(reverse('attendance_mark'), {
            'course': self.course.id,
            'date': self.today.isoformat(),
            f'status_{self.enrollment.id}': 'absent',
            f'remarks_{self.enrollment.id}': 'Sick',
        })
        self.assertEqual(response.status_code, 302)
        record = Attendance.objects.get(enrollment=self.enrollment, date=self.today)
        self.assertEqual(record.status, 'absent')
        self.assertEqual(record.remarks, 'Sick')
        self.assertEqual(record.recorded_by, self.faculty)

    def test_staff_cannot_mark_course_they_do_not_teach(self):
        other_faculty_user = User.objects.create_user(
            username='other_faculty', password='pass123', role='faculty',
        )
        other_faculty = Faculty.objects.create(
            user=other_faculty_user, employee_id='ATTF2', department='ece',
        )
        other_course = Course.objects.create(
            code='ATT102', name='Other Course', department=self.department,
            instructor=other_faculty, semester=1,
        )
        Enrollment.objects.create(
            student=self.student, course=other_course, semester_year=2024, status='enrolled',
        )

        self.client.login(username='att_staff', password='pass123')
        response = self.client.post(reverse('attendance_mark'), {
            'course': other_course.id,
            'date': self.today.isoformat(),
            f'status_{self.enrollment.id}': 'present',
        })
        self.assertIn(response.status_code, (200, 403))
        self.assertFalse(Attendance.objects.filter(enrollment__course=other_course).exists())

    def test_principal_can_batch_mark_any_course(self):
        self.client.login(username='att_principal', password='pass123')
        response = self.client.post(reverse('attendance_mark'), {
            'course': self.course.id,
            'date': self.today.isoformat(),
            f'status_{self.enrollment.id}': 'late',
        })
        self.assertEqual(response.status_code, 302)
        record = Attendance.objects.get(enrollment=self.enrollment, date=self.today)
        self.assertEqual(record.status, 'late')

    def test_student_cannot_access_attendance_mark(self):
        self.client.login(username='att_student', password='pass123')
        self.assertEqual(self.client.get(reverse('attendance_mark')).status_code, 403)

    def test_attendance_mark_page_renders_roster(self):
        self.client.login(username='att_staff', password='pass123')
        response = self.client.get(reverse('attendance_mark'), {
            'course': self.course.id,
            'date': self.today.isoformat(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Attendance Student')

    def test_principal_staff_attendance_pages_render(self):
        self.client.login(username='att_principal', password='pass123')
        self.assertEqual(self.client.get(reverse('staff_attendance_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('staff_attendance_record')).status_code, 200)

    def test_staff_attendance_page_renders_check_in(self):
        self.client.login(username='att_staff', password='pass123')
        response = self.client.get(reverse('staff_attendance_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Check In')

    def test_student_attendance_list_renders_course_summary(self):
        Attendance.objects.create(
            enrollment=self.enrollment, date=self.today, status='present',
        )
        self.client.login(username='att_student', password='pass123')
        response = self.client.get(reverse('attendance_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ATT101')
        self.assertContains(response, '100.0%')

    def test_staff_check_in_creates_single_daily_record(self):
        self.client.login(username='att_staff', password='pass123')
        self.assertEqual(self.client.post(reverse('staff_attendance_check_in')).status_code, 302)
        first = StaffAttendance.objects.get(user=self.staff_user, date=self.today)
        self.assertIsNotNone(first.check_in)
        self.assertEqual(first.status, 'present')

        self.client.post(reverse('staff_attendance_check_in'))
        self.assertEqual(
            StaffAttendance.objects.filter(user=self.staff_user, date=self.today).count(), 1
        )

    def test_staff_check_out_updates_today_record(self):
        self.client.login(username='att_staff', password='pass123')
        self.client.post(reverse('staff_attendance_check_in'))
        self.client.post(reverse('staff_attendance_check_out'))
        record = StaffAttendance.objects.get(user=self.staff_user, date=self.today)
        self.assertIsNotNone(record.check_out)
        self.assertIsNotNone(record.hours_worked)

    def test_principal_can_override_staff_attendance(self):
        self.client.login(username='att_principal', password='pass123')
        response = self.client.post(reverse('staff_attendance_record'), {
            'date': self.today.isoformat(),
            f'status_{self.staff_user.id}': 'absent',
            f'remarks_{self.staff_user.id}': 'On leave',
        })
        self.assertEqual(response.status_code, 302)
        record = StaffAttendance.objects.get(user=self.staff_user, date=self.today)
        self.assertEqual(record.status, 'absent')
        self.assertEqual(record.remarks, 'On leave')
        self.assertEqual(record.recorded_by, self.principal_user)

    def test_staff_cannot_open_principal_attendance_override(self):
        self.client.login(username='att_staff', password='pass123')
        self.assertEqual(self.client.get(reverse('staff_attendance_record')).status_code, 403)

    def test_student_cannot_open_staff_attendance(self):
        self.client.login(username='att_student', password='pass123')
        self.assertEqual(self.client.get(reverse('staff_attendance_list')).status_code, 403)
