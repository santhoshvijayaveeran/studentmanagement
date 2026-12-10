"""Business-event helpers for the notification system.

Event handlers call these small functions so that notification wording and
deduplication live in one place rather than in views or signals.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.utils import timezone

from .models import NotificationType
from .services import notify_user, notify_users

logger = logging.getLogger(__name__)


def _full_name(user) -> str:
    return user.get_full_name() or user.username


def notify_principals(
    title: str,
    message: str,
    notification_type=NotificationType.ANNOUNCEMENT,
    key: str = '',
    *,
    context: dict | None = None,
):
    from students.models import User

    recipients = User.objects.filter(role__in=('principal', 'admin'), is_active=True)
    if not recipients.exists():
        recipients = User.objects.filter(is_superuser=True, is_active=True)
    for principal in recipients:
        try:
            notify_user(
                principal, title, message, notification_type,
                deduplication_key=f'{key}:{principal.pk}' if key else '',
                context=context,
            )
        except Exception:
            logger.exception('Could not notify principal %s', principal.pk)


def welcome_user(user) -> None:
    role_label = user.get_role_display()
    notify_user(
        user,
        f'Welcome to {getattr(settings, "INSTITUTION_NAME", "SANZA Univercity")}',
        (
            f'Hello {_full_name(user)},\n\n'
            f'Your {role_label} account has been created successfully. '
            'You can now sign in to the portal to view your classes, attendance, '
            'grades and notifications.\n\n'
            'If you did not create this account, please contact support immediately.'
        ),
        NotificationType.ACCOUNT,
        deduplication_key=f'welcome:{user.pk}',
        template_name='notifications/emails/welcome.html',
        context={'cta_url': _site_url('/students/login/'), 'cta_label': 'Sign in'},
    )


def new_registration_for_principal(user) -> None:
    pending = getattr(user, 'approval_status', 'approved') == 'pending'
    action = (
        ' It is awaiting approval in the Account Approvals screen.'
        if pending else ' No approval action is required.'
    )
    notify_principals(
        f'New {user.get_role_display()} registration',
        (
            f'{_full_name(user)} ({user.username}) has registered as '
            f'{user.get_role_display()}.{action}'
        ),
        NotificationType.ACCOUNT,
        key=f'registration:{user.pk}',
        context={'cta_url': _site_url('/students/admin/approvals/'), 'cta_label': 'Review approvals'} if pending else None,
    )


def account_status(user, approved: bool, reason: str = '') -> None:
    if approved:
        title = 'Your account has been approved'
        message = 'Your account is now active. Welcome aboard!'
        template = 'notifications/emails/account_approved.html'
    else:
        title = 'Your account registration was not approved'
        message = reason or 'Please contact the administration office for more details.'
        template = 'notifications/emails/account_rejected.html'
    notify_user(
        user, title, message, NotificationType.ACCOUNT,
        deduplication_key=f'account-status:{user.pk}:{"approved" if approved else "rejected"}',
        template_name=template,
    )


def attendance_absent(student, course, date, percentage: float | None = None) -> None:
    if not getattr(student, 'user_id', None):
        return
    suffix = f' Current attendance is {percentage:.1f}%.' if percentage is not None else ''
    notify_user(
        student.user,
        f'Absence recorded for {course.code}',
        (
            f'You were marked absent in {course.code} ({course.name}) on '
            f'{date:%B %d, %Y}.{suffix} Please contact your instructor if this '
            'is incorrect.'
        ),
        NotificationType.ATTENDANCE,
        deduplication_key=f'attendance:{student.pk}:{course.pk}:{date.isoformat()}:absent',
        template_name='notifications/emails/attendance_alert.html',
    )


def low_attendance(student, course, percentage: float) -> None:
    if not getattr(student, 'user_id', None):
        return
    notify_user(
        student.user,
        f'Low attendance warning for {course.code}',
        (
            f'Your attendance in {course.code} ({course.name}) is currently '
            f'{percentage:.1f}%, below the required 75%. Please attend upcoming '
            'classes or speak with your instructor.'
        ),
        NotificationType.ATTENDANCE,
        deduplication_key=(
            f'low-attendance:{student.pk}:{course.pk}:{timezone.localdate():%G-W%V}'
        ),
        template_name='notifications/emails/attendance_alert.html',
        context={'percentage': f'{percentage:.1f}', 'course_code': course.code},
    )
    notify_principals(
        f'Low attendance alert: {student.name}',
        f'{student.name} ({student.roll_number}) is at {percentage:.1f}% attendance in {course.code}.',
        NotificationType.ATTENDANCE,
        key=(
            f'low-attendance-principal:{student.pk}:{course.pk}:'
            f'{timezone.localdate():%G-W%V}'
        ),
    )


def enrollment_confirmed(enrollment) -> None:
    """Confirm a course enrollment without bypassing preferences or logs."""
    student = enrollment.student
    if not getattr(student, 'user_id', None):
        return
    course = enrollment.course
    instructor = getattr(course.instructor, 'user', None)
    instructor_name = _full_name(instructor) if instructor else 'To be assigned'
    notify_user(
        student.user,
        f'Enrollment confirmed: {course.code}',
        (
            f'Your enrollment in {course.code} ({course.name}) has been confirmed.\n'
            f'Instructor: {instructor_name}\n'
            f'Semester: {enrollment.semester}\n'
            f'Credits: {course.credits}'
        ),
        NotificationType.ACCOUNT,
        deduplication_key=f'enrollment:{enrollment.pk}',
        template_name='notifications/emails/enrollment_confirmed.html',
        context={
            'course_code': course.code,
            'course_name': course.name,
            'instructor_name': instructor_name,
            'semester': enrollment.semester,
            'credits': str(course.credits),
        },
    )


def academic_warning(transcript) -> None:
    """Send an academic-standing notice at most once per month."""
    student = transcript.student
    if not getattr(student, 'user_id', None):
        return
    today = timezone.localdate()
    notify_user(
        student.user,
        f'Academic standing update: {transcript.get_academic_standing_display()}',
        (
            f'Your current academic standing is {transcript.get_academic_standing_display()}.\n'
            f'Cumulative GPA: {transcript.cumulative_gpa}/4.0\n'
            f'Courses passed: {transcript.total_courses_passed}\n'
            f'Courses failed: {transcript.total_courses_failed}\n\n'
            'Please meet with your academic advisor to discuss your progress.'
        ),
        NotificationType.EXAM,
        deduplication_key=(
            f'academic-standing:{student.pk}:{transcript.academic_standing}:'
            f'{today:%Y-%m}'
        ),
        template_name='notifications/emails/academic_warning.html',
        context={
            'standing': transcript.get_academic_standing_display(),
            'cumulative_gpa': str(transcript.cumulative_gpa),
        },
    )


def grade_released(grade) -> None:
    student = grade.enrollment.student
    if not getattr(student, 'user_id', None):
        return
    course = grade.enrollment.course
    notify_user(
        student.user,
        f'Result published for {course.code}',
        (
            f'Your result for {course.code} ({course.name}) has been published.\n'
            f'Grade: {grade.grade or "—"}\nPercentage: {grade.get_percentage():.1f}%'
        ),
        NotificationType.EXAM,
        deduplication_key=f'grade:{grade.pk}:{getattr(grade, "released_date", None)}',
        template_name='notifications/emails/exam_result.html',
        context={
            'course_code': course.code,
            'grade': grade.grade or '—',
            'percentage': f'{grade.get_percentage():.1f}',
        },
    )


def fee_paid(fee) -> None:
    student = fee.student
    if not getattr(student, 'user_id', None):
        return
    notify_user(
        student.user,
        f'Fee payment confirmed: {fee.get_fee_type_display()}',
        (
            f'We have received your payment for {fee.get_fee_type_display()} '
            f'({fee.semester}/{fee.year}). Amount paid: {fee.paid_amount}. '
            f'Outstanding balance: {fee.outstanding_amount}.'
        ),
        NotificationType.FEE,
        deduplication_key=f'fee-paid:{fee.pk}:{fee.payment_date or timezone.localdate()}',
        template_name='notifications/emails/fee_payment_success.html',
    )


def fee_reminder(fee, days_until_due: int) -> None:
    student = fee.student
    if not getattr(student, 'user_id', None):
        return
    if days_until_due < 0:
        timing = f'overdue by {abs(days_until_due)} day(s)'
        title = f'Overdue fee: {fee.get_fee_type_display()}'
    elif days_until_due == 0:
        timing = 'due today'
        title = f'Fee due today: {fee.get_fee_type_display()}'
    else:
        timing = f'due in {days_until_due} day(s)'
        title = f'Fee reminder: {fee.get_fee_type_display()}'
    notify_user(
        student.user,
        title,
        (
            f'Your {fee.get_fee_type_display()} payment of {fee.amount} was due on '
            f'{fee.due_date:%B %d, %Y} ({timing}). '
            f'Outstanding balance: {fee.outstanding_amount}.'
        ),
        NotificationType.FEE,
        deduplication_key=f'fee-reminder:{fee.pk}:{fee.due_date.isoformat()}',
        template_name='notifications/emails/fee_reminder.html',
        context={'amount': str(fee.amount), 'due_date': fee.due_date.isoformat()},
    )


def exam_published(exam) -> None:
    from students.models import Enrollment

    course = exam.course
    enrollments = Enrollment.objects.filter(course=course, status='enrolled').select_related('student__user')
    users = [e.student.user for e in enrollments if e.student.user_id]
    notify_users(
        users,
        f'Exam schedule published for {course.code}',
        (
            f'{exam.get_exam_type_display()} for {course.code} is scheduled on '
            f'{exam.date:%B %d, %Y} from {exam.start_time:%H:%M} to {exam.end_time:%H:%M}.'
        ),
        NotificationType.EXAM,
        template_name='notifications/emails/exam_schedule.html',
        context={
            'course_code': course.code,
            'exam_date': exam.date.isoformat(),
            'start_time': exam.start_time.strftime('%H:%M'),
            'end_time': exam.end_time.strftime('%H:%M'),
        },
    )


def leave_submitted(leave) -> None:
    """Tell principals that a new leave request needs review."""
    notify_principals(
        'New leave request',
        (
            f'{_full_name(leave.user)} requested leave from '
            f'{leave.start_date:%B %d, %Y} to {leave.end_date:%B %d, %Y}.\n'
            f'Reason: {leave.reason}'
        ),
        NotificationType.LEAVE,
        key=f'leave-submitted:{leave.pk}',
        context={
            'cta_url': _site_url('/students/leave/approvals/'),
            'cta_label': 'Review leave requests',
        },
    )


def leave_status(leave) -> None:
    if not getattr(leave, 'user_id', None):
        return
    approved = leave.status == 'approved'
    notify_user(
        leave.user,
        f'Leave request {leave.get_status_display().lower()}',
        (
            f'Your leave request from {leave.start_date:%B %d, %Y} to '
            f'{leave.end_date:%B %d, %Y} has been {leave.get_status_display().lower()}.'
            + (f' Reason: {leave.rejection_reason}' if leave.rejection_reason else '')
        ),
        NotificationType.LEAVE,
        deduplication_key=f'leave:{leave.pk}:{leave.status}',
        template_name='notifications/emails/leave_status.html',
        context={'status': leave.get_status_display()},
    )


def password_changed(user) -> None:
    """Security notice sent after a password change (cannot be opted out)."""
    notify_user(
        user,
        'Your password was changed',
        (
            f'The password for your account ({user.username}) was changed on '
            f'{timezone.localtime():%B %d, %Y at %H:%M}. If you did not make '
            'this change, reset your password immediately and contact support.'
        ),
        NotificationType.SECURITY,
        deduplication_key=f'password-changed:{user.pk}:{timezone.now().isoformat()}',
        template_name='notifications/emails/password_changed.html',
    )


def security_alert(user, title: str, message: str, *, key: str = '') -> None:
    """Generic security notification; always delivered regardless of prefs."""
    notify_user(
        user,
        title,
        message,
        NotificationType.SECURITY,
        deduplication_key=key,
        template_name='notifications/emails/password_changed.html',
    )


def send_announcement(users, title: str, message: str, sender=None) -> list:
    notification_type = NotificationType.ANNOUNCEMENT
    context = {
        'cta_url': _site_url('/notifications/'),
        'cta_label': 'Open notifications',
        'sender_name': _full_name(sender) if sender else '',
    }
    return notify_users(
        users, title, message, notification_type,
        template_name='notifications/emails/announcement.html',
        context=context,
    )


def _site_url(path: str) -> str:
    base = getattr(settings, 'FRONTEND_BASE_URL', 'http://localhost:8000').rstrip('/')
    return f'{base}{path}'
