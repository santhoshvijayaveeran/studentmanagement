"""URL routes for the native Django Nexus ERP console."""

from django.urls import path

from erp.views import auth, courses, dashboard, faculty, fees, grades, reports, students

urlpatterns = [
    path('', auth.index, name='erp_index'),
    path('login/', auth.erp_login, name='erp_login'),
    path('logout/', auth.erp_logout, name='erp_logout'),

    path('dashboard/', dashboard.dashboard, name='erp_dashboard'),

    # Students
    path('students/', students.students_list, name='erp_students'),
    path('students/new/', students.student_create, name='erp_student_create'),
    path('students/import/', students.students_import, name='erp_students_import'),
    path('students/export/', students.students_export, name='erp_students_export'),
    path('students/bulk/', students.students_bulk, name='erp_students_bulk'),
    path('students/<int:pk>/', students.student_detail, name='erp_student_detail'),
    path('students/<int:pk>/edit/', students.student_edit, name='erp_student_edit'),
    path('students/<int:pk>/transcript/', students.student_transcript, name='erp_student_transcript'),
    path('students/<int:pk>/archive/', students.student_archive, name='erp_student_archive'),

    # Faculty
    path('faculty/', faculty.faculty_list, name='erp_faculty'),
    path('faculty/new/', faculty.faculty_create, name='erp_faculty_create'),
    path('faculty/export/', faculty.faculty_export, name='erp_faculty_export'),
    path('faculty/<int:pk>/', faculty.faculty_workload, name='erp_faculty_workload'),
    path('faculty/<int:pk>/edit/', faculty.faculty_edit, name='erp_faculty_edit'),
    path('faculty/<int:pk>/archive/', faculty.faculty_archive, name='erp_faculty_archive'),

    # Courses
    path('courses/', courses.courses_list, name='erp_courses'),
    path('courses/new/', courses.course_create, name='erp_course_create'),
    path('courses/export/', courses.courses_export, name='erp_course_export'),
    path('courses/<int:pk>/', courses.course_detail, name='erp_course_detail'),
    path('courses/<int:pk>/edit/', courses.course_edit, name='erp_course_edit'),
    path('courses/<int:pk>/archive/', courses.course_archive, name='erp_course_archive'),

    # Fees
    path('fees/', fees.fees_list, name='erp_fees'),
    path('fees/new/', fees.invoice_create, name='erp_invoice_create'),
    path('fees/batch/', fees.batch_invoice, name='erp_fees_batch'),
    path('fees/payments/', fees.payments_list, name='erp_payments'),
    path('fees/export/', fees.fees_export, name='erp_fees_export'),
    path('fees/<int:pk>/', fees.invoice_detail, name='erp_invoice_detail'),
    path('fees/<int:pk>/edit/', fees.invoice_edit, name='erp_invoice_edit'),
    path('fees/<int:pk>/pay/', fees.invoice_pay, name='erp_invoice_pay'),
    path('fees/<int:pk>/waive/', fees.invoice_waive, name='erp_invoice_waive'),
    path('fees/<int:pk>/remind/', fees.invoice_remind, name='erp_invoice_remind'),

    # Grades
    path('grades/', grades.grades_list, name='erp_grades'),
    path('grades/batch/', grades.grade_batch_entry, name='erp_grades_batch'),
    path('grades/moderate/', grades.grade_moderate, name='erp_grades_moderate'),
    path('grades/publish/', grades.grade_publish, name='erp_grades_publish'),
    path('grades/export/', grades.grades_export, name='erp_grades_export'),
    path('grades/<int:pk>/edit/', grades.grade_edit, name='erp_grade_edit'),

    # Reports
    path('reports/', reports.reports_page, name='erp_reports'),
    path('reports/export/', reports.reports_export, name='erp_reports_export'),
    path('reports/activity/', reports.activity_log, name='erp_activity_log'),
]
