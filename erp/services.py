"""Business logic and dashboard aggregation for the Nexus ERP.

Keeping these calculations in one module means the REST API, the HTML
console and any future reports all display identical numbers.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

# The legacy dataset stores departments as short lowercase codes (``cse``,
# ``me``, ...) while the Department registry uses the official codes (``CS``,
# ``ME``, ...).  These aliases let filters, KPI counts and charts reconcile the
# two without duplicating department rows.
DEPARTMENT_ALIASES = {
    'CS': {'cs', 'cse', 'computer science'},
    'CE': {'ce', 'civil'},
    'ECE': {'ece', 'electronics'},
    'EEE': {'eee', 'electrical'},
    'ME': {'me', 'mechanical'},
    'IT': {'it', 'information technology'},
}


def department_codes(value):
    """Return every casing/alias variant that may identify a department."""
    value = str(value or '').strip()
    if not value:
        return set()
    upper = value.upper()
    return {value, value.lower(), upper} | DEPARTMENT_ALIASES.get(upper, set())


def department_q(field, value):
    """Build an OR query matching ``field`` against a department code/alias."""
    query = Q(pk__in=[])
    for code in department_codes(value):
        if code:
            query |= Q(**{f'{field}__iexact': code})
    return query


LEGACY_DEPARTMENT_CODES = {
    'CS': 'cse',
    'CE': 'ce',
    'ECE': 'ece',
    'EEE': 'eee',
    'ME': 'me',
    'IT': 'it',
}


def legacy_department_code(value):
    """Normalise a registry code/name to the legacy ``cse``-style choice."""
    value = str(value or '').strip()
    if not value:
        return value
    upper = value.upper()
    if upper in LEGACY_DEPARTMENT_CODES:
        return LEGACY_DEPARTMENT_CODES[upper]
    for code, aliases in DEPARTMENT_ALIASES.items():
        if value.lower() in aliases:
            return LEGACY_DEPARTMENT_CODES.get(code, code.lower())
    match = Department.objects.filter(
        Q(code__iexact=value) | Q(name__iexact=value)
    ).first()
    if match:
        return LEGACY_DEPARTMENT_CODES.get(match.code.upper(), match.code.lower())
    return value.lower()

from students.models import (
    AcademicTerm,
    ActivityLog,
    Announcement,
    Attendance,
    Course,
    Department,
    Enrollment,
    Exam,
    Faculty,
    Fee,
    Grade,
    Payment,
    Student,
    Transcript,
)


def current_term():
    term = AcademicTerm.objects.filter(is_current=True).first()
    if term:
        return term
    today = timezone.localdate()
    return AcademicTerm.objects.filter(start_date__lte=today, end_date__gte=today).first()


def term_label():
    term = current_term()
    return term.name if term else 'Current Term'


def pct(part, whole, places=1):
    if not whole:
        return 0.0
    return round(float(part) / float(whole) * 100, places)


def money(value):
    return float(Decimal(value or 0).quantize(Decimal('0.01')))


def gpa_from_percentage(value):
    if value is None:
        return 0.0
    return round(float(value) / 25.0, 2)


# ---------------------------------------------------------------------------
# Activity trail
# ---------------------------------------------------------------------------
def record_activity(*, actor, module, action, description, target_type='', target_id='', metadata=None):
    return ActivityLog.log(
        actor=actor,
        module=module,
        action=action,
        description=description,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata or {},
    )


def notify_user_safe(user, title, message, notification_type='ANNOUNCEMENT'):
    """Create an in-app notification without ever failing the API request."""
    if not user:
        return None
    try:
        from notifications.services import notify_user
        return notify_user(user, title, message, notification_type=notification_type)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def _student_kpis():
    students = Student.objects.filter(is_deleted=False)
    total_students = students.count()
    capacity = Department.objects.aggregate(total=Sum('total_seats'))['total'] or 0

    attendance = Attendance.objects.all()
    total_att = attendance.count()
    present_att = attendance.filter(status__in=['present', 'late', 'excused']).count()

    faculty = Faculty.objects.filter(is_deleted=False)
    courses = Course.objects.filter(is_deleted=False)

    fee_totals = Fee.objects.filter(is_deleted=False).aggregate(
        billed=Sum('amount'), paid=Sum('paid_amount')
    )
    billed = fee_totals['billed'] or 0
    paid = fee_totals['paid'] or 0
    outstanding = max(billed - paid, 0)

    today = timezone.localdate()
    upcoming = Exam.objects.filter(date__gte=today).exclude(status='cancelled')

    at_risk = _at_risk_students(limit=None)
    return {
        'total_students': total_students,
        'student_capacity': capacity,
        'capacity_utilisation': pct(total_students, capacity),
        'total_faculty': faculty.count(),
        'faculty_full_time': faculty.filter(employment_type='full_time').count(),
        'faculty_adjunct': faculty.exclude(employment_type='full_time').count(),
        'total_courses': courses.count(),
        'active_courses': courses.filter(status='active').count(),
        'total_departments': Department.objects.count(),
        'attendance_rate': pct(present_att, total_att),
        'attendance_total': total_att,
        'exams_scheduled': upcoming.count(),
        'exams_today': upcoming.filter(date=today).count(),
        'fees_billed': money(billed),
        'fees_collected': money(paid),
        'fees_outstanding': money(outstanding),
        'collection_rate': pct(paid, billed),
        'at_risk_count': len(at_risk) if at_risk is not None else 0,
        'fee_impacted_accounts': Fee.objects.filter(
            is_deleted=False, payment_status__in=['pending', 'partial', 'overdue']
        ).values('student').distinct().count(),
        'scholarship_total': money(
            Fee.objects.filter(payment_status='waived').aggregate(total=Sum('amount'))['total'] or 0
        ),
        'students': students,
    }


def dashboard_summary():
    data = _student_kpis()
    students = data.pop('students')
    # Student standing breakdown
    standing = {row['status']: row['count'] for row in students.values('status').annotate(count=Count('id'))}
    data['standing_breakdown'] = standing
    data['current_term'] = term_label()
    data['current_week'] = getattr(current_term(), 'week_number', None)
    # Undergraduate / postgraduate split inferred from program text.
    data['undergraduate'] = students.exclude(program__icontains='M').count()
    data['postgraduate'] = students.filter(program__icontains='M').count()
    data['international'] = students.filter(address__icontains='international').count()
    return data


def enrollment_trend(months=6):
    """New enrollments per month for the last ``months`` months."""
    today = timezone.localdate()
    start = (today.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    rows = (
        Student.objects.filter(is_deleted=False, created_at__date__gte=start)
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(count=Count('id'))
        .order_by('month')
    )
    by_month = {row['month'].strftime('%Y-%m'): row['count'] for row in rows if row['month']}
    labels, values = [], []
    cursor = start
    for _ in range(months):
        labels.append(cursor.strftime('%b %Y'))
        values.append(by_month.get(cursor.strftime('%Y-%m'), 0))
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    return {'labels': labels, 'values': values}


def attendance_trend(days=14):
    today = timezone.localdate()
    labels, values = [], []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        records = Attendance.objects.filter(date=day)
        total = records.count()
        present = records.filter(status__in=['present', 'late', 'excused']).count()
        labels.append(day.strftime('%d %b'))
        values.append(pct(present, total))
    return {'labels': labels, 'values': values}


def department_gpa():
    rows = (
        Department.objects.annotate(
            avg_percentage=Avg('courses__enrollments__grade__percentage'),
        )
        .order_by('-avg_percentage')
    )
    result = []
    total_enrolled = Student.objects.filter(is_deleted=False).count() or 1
    for dept in rows:
        students = Student.objects.filter(
            department_q('department', dept.code), is_deleted=False
        ).count()
        result.append({
            'id': dept.id,
            'code': dept.code,
            'name': dept.name,
            'school': dept.school or dept.name,
            'gpa': gpa_from_percentage(dept.avg_percentage),
            'student_count': students,
            'share': pct(students, total_enrolled),
        })
    return result


def fee_composition():
    rows = Fee.objects.filter(is_deleted=False).values('fee_type').annotate(total=Sum('amount')).order_by('-total')
    grand = sum(row['total'] or 0 for row in rows) or 1
    labels = dict(Fee.FEE_TYPE_CHOICES)
    return [
        {
            'key': row['fee_type'],
            'label': labels.get(row['fee_type'], row['fee_type']),
            'total': money(row['total'] or 0),
            'share': pct(row['total'] or 0, grand),
        }
        for row in rows
    ]


def monthly_collections(months=6):
    today = timezone.localdate()
    start = (today.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    rows = (
        Payment.objects.filter(status='completed', paid_at__date__gte=start)
        .annotate(month=TruncMonth('paid_at'))
        .values('month')
        .annotate(total=Sum('amount'))
        .order_by('month')
    )
    by_month = {row['month'].strftime('%Y-%m'): float(row['total'] or 0) for row in rows if row['month']}
    labels, values = [], []
    cursor = start
    for _ in range(months):
        labels.append(cursor.strftime('%b'))
        values.append(by_month.get(cursor.strftime('%Y-%m'), 0.0))
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    return {'labels': labels, 'values': values}


def _at_risk_students(limit=10):
    """Students with weak GPA or low attendance, ranked by severity."""
    results = []
    students = (
        Student.objects.filter(is_deleted=False)
        .select_related('advisor__user', 'transcript')
        .prefetch_related('enrollments__attendances')
    )
    for student in students:
        gpa = float(student.transcript.cumulative_gpa) if hasattr(student, 'transcript') else 0.0
        attendance_qs = Attendance.objects.filter(enrollment__student=student)
        total = attendance_qs.count()
        present = attendance_qs.filter(status__in=['present', 'late', 'excused']).count()
        attendance = pct(present, total)
        if gpa and gpa >= 2.5 and attendance >= 75:
            continue
        if student.status in ('active', 'warning', 'probation') and (gpa < 2.5 or (total and attendance < 75)):
            results.append({
                'id': student.id,
                'name': student.name,
                'roll_number': student.roll_number,
                'initials': ''.join(part[0] for part in student.name.split()[:2]).upper(),
                'department': student.get_department_display(),
                'program': student.program,
                'year': student.current_year,
                'gpa': round(gpa, 2),
                'attendance': attendance,
                'advisor': student.advisor.user.get_full_name() if student.advisor_id else 'Unassigned',
                'status': student.status,
            })
    results.sort(key=lambda row: (row['gpa'], row['attendance']))
    return results[:limit] if limit else results


def upcoming_exams(limit=5):
    today = timezone.localdate()
    now = timezone.now()
    exams = (
        Exam.objects.filter(date__gte=today)
        .exclude(status='cancelled')
        .select_related('course', 'classroom', 'invigilator__user', 'course__department')
        .order_by('date', 'start_time')[:limit]
    )
    items = []
    for exam in exams:
        naive_start = datetime.combine(exam.date, exam.start_time)
        starts = timezone.make_aware(naive_start) if timezone.is_naive(naive_start) else naive_start
        delta = starts - now
        minutes = int(delta.total_seconds() // 60)
        if minutes < 0:
            countdown = 'In progress'
        elif minutes < 60:
            countdown = f'in {minutes}m'
        elif minutes < 24 * 60:
            countdown = f'in {minutes // 60}h {minutes % 60}m'
        else:
            countdown = exam.date.strftime('%d %b')
        items.append({
            'id': exam.id,
            'course_code': exam.course.code,
            'course_name': exam.course.name,
            'exam_type': exam.get_exam_type_display(),
            'date': exam.date,
            'start_time': exam.start_time,
            'end_time': exam.end_time,
            'room': str(exam.classroom) if exam.classroom_id else 'TBA',
            'invigilator': exam.invigilator.user.get_full_name() if exam.invigilator_id else 'TBA',
            'countdown': countdown,
            'status': exam.status,
        })
    return items


def recent_activity(limit=10):
    qs = ActivityLog.objects.select_related('actor')[:limit]
    items = []
    for log in qs:
        items.append({
            'id': log.id,
            'actor': (log.actor.get_full_name() or log.actor.username) if log.actor_id else 'System',
            'module': log.module,
            'action': log.action,
            'description': log.description,
            'created_at': log.created_at,
            'initials': ''.join(p[0] for p in ((log.actor.get_full_name() or log.actor.username) if log.actor_id else 'System').split()[:2]).upper(),
        })
    return items


def dashboard_overview():
    summary = dashboard_summary()
    return {
        'summary': summary,
        'enrollment_trend': enrollment_trend(),
        'attendance_trend': attendance_trend(),
        'departments': department_gpa(),
        'fee_composition': fee_composition(),
        'monthly_collections': monthly_collections(),
        'at_risk': _at_risk_students(),
        'upcoming_exams': upcoming_exams(),
        'activity': recent_activity(),
        'announcements': AnnouncementSerializerLite.list_active(),
    }


class AnnouncementSerializerLite:
    @staticmethod
    def list_active():
        qs = Announcement.objects.filter(is_active=True)[:4]
        return [
            {
                'id': a.id,
                'title': a.title,
                'body': a.body,
                'priority': a.priority,
                'audience': a.audience,
                'published_at': a.published_at,
            }
            for a in qs
        ]


# ---------------------------------------------------------------------------
# Student metrics
# ---------------------------------------------------------------------------
def student_metrics_map(students):
    """Bulk-compute GPA, attendance and fee status for a list/queryset."""
    ids = [s.id for s in students]
    gpas = dict(
        Transcript.objects.filter(student_id__in=ids).values_list('student_id', 'cumulative_gpa')
    )
    attendance_rows = (
        Attendance.objects.filter(enrollment__student_id__in=ids)
        .values('enrollment__student_id')
        .annotate(total=Count('id'), present=Count('id', filter=Q(status__in=['present', 'late', 'excused'])))
    )
    attendance = {
        row['enrollment__student_id']: pct(row['present'], row['total'])
        for row in attendance_rows
    }
    fee_rows = (
        Fee.objects.filter(student_id__in=ids, is_deleted=False)
        .values('student_id')
        .annotate(billed=Sum('amount'), paid=Sum('paid_amount'))
    )
    fee_status = {}
    for row in fee_rows:
        billed = row['billed'] or 0
        paid = row['paid'] or 0
        if billed <= 0:
            fee_status[row['student_id']] = 'No invoice'
        elif paid >= billed:
            fee_status[row['student_id']] = 'Cleared (100%)'
        elif paid > 0:
            fee_status[row['student_id']] = 'Installment Due'
        else:
            fee_status[row['student_id']] = 'Pending'
    for student in students:
        student.cached_gpa = gpas.get(student.id, 0)
        student.cached_attendance = attendance.get(student.id, 0)
        student.cached_fee_status = fee_status.get(student.id, 'No invoice')
    return students


# ---------------------------------------------------------------------------
# Fees
# ---------------------------------------------------------------------------
def fee_statistics():
    invoices = Fee.objects.filter(is_deleted=False)
    totals = invoices.aggregate(
        billed=Sum('amount'), paid=Sum('paid_amount'),
        discount=Sum('discount_amount'),
    )
    billed = totals['billed'] or 0
    paid = totals['paid'] or 0
    status_counts = {
        row['payment_status']: row['count']
        for row in invoices.values('payment_status').annotate(count=Count('id'))
    }
    return {
        'billed': money(billed),
        'collected': money(paid),
        'outstanding': money(max(billed - paid, 0)),
        'discounts': money(totals['discount'] or 0),
        'collection_rate': pct(paid, billed),
        'invoice_count': invoices.count(),
        'status_counts': status_counts,
        'impacted_students': invoices.filter(
            payment_status__in=['pending', 'partial', 'overdue']
        ).values('student').distinct().count(),
        'scholarship_count': invoices.filter(payment_status='waived').count(),
        'scholarship_total': money(
            invoices.filter(payment_status='waived').aggregate(total=Sum('amount'))['total'] or 0
        ),
        'composition': fee_composition(),
        'monthly_collections': monthly_collections(),
        'recent_payments': [
            {
                'id': p.id,
                'receipt_number': p.receipt_number,
                'student': p.fee.student.name,
                'invoice': p.fee.invoice_number,
                'amount': money(p.amount),
                'method': p.get_method_display(),
                'paid_at': p.paid_at,
            }
            for p in Payment.objects.select_related('fee__student')[:8]
        ],
    }


def record_payment(*, fee, amount, method, reference='', notes='', actor=None, paid_at=None):
    """Record a payment, update the invoice and notify the student."""
    amount = Decimal(amount)
    payment = Payment.objects.create(
        fee=fee,
        amount=amount,
        method=method,
        reference=reference,
        notes=notes,
        paid_at=paid_at or timezone.now(),
        recorded_by=actor if getattr(actor, 'is_authenticated', False) else None,
        status='completed',
    )
    fee.paid_amount = (fee.paid_amount or 0) + amount
    if fee.paid_amount > fee.amount:
        fee.paid_amount = fee.amount
    fee.payment_date = timezone.localdate()
    fee.method = method
    fee.refresh_status(save=False)
    # Direct save so the waived status is preserved and invoice number is kept.
    Fee.objects.filter(pk=fee.pk).update(
        paid_amount=fee.paid_amount,
        payment_date=fee.payment_date,
        method=fee.method,
        payment_status=fee.payment_status,
        updated_at=timezone.now(),
    )
    fee.refresh_from_db()
    record_activity(
        actor=actor, module='fees', action='payment',
        description=f"Payment of ${amount:,.2f} recorded for {fee.student.name} ({fee.invoice_number}).",
        target_type='Fee', target_id=fee.id,
    )
    if fee.student.user_id:
        notify_user_safe(
            fee.student.user,
            'Payment received',
            f"We received ${amount:,.2f} towards invoice {fee.invoice_number}. Remaining balance: ${fee.outstanding_amount:,.2f}.",
            'FEE',
        )
    return payment


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------
def grade_statistics():
    transcripts = Transcript.objects.all()
    avg_gpa = transcripts.aggregate(avg=Avg('cumulative_gpa'))['avg'] or 0
    honor_roll = transcripts.filter(cumulative_gpa__gte=3.7).count()
    probation = transcripts.filter(cumulative_gpa__lt=2.0).count()

    total_courses = Course.objects.filter(is_deleted=False).count()
    submitted_courses = (
        Grade.objects.filter(enrollment__course__isnull=False)
        .values('enrollment__course').distinct().count()
    )
    distribution = {
        row['grade']: row['count']
        for row in Grade.objects.values('grade').annotate(count=Count('id'))
    }
    total_graded = sum(distribution.values()) or 1
    return {
        'average_cgpa': round(float(avg_gpa), 2),
        'honor_roll': honor_roll,
        'honor_roll_percentage': pct(honor_roll, Student.objects.filter(is_deleted=False).count()),
        'probation': probation,
        'submission_rate': pct(submitted_courses, total_courses),
        'submitted_courses': submitted_courses,
        'total_courses': total_courses,
        'distribution': [
            {
                'grade': grade,
                'count': distribution.get(grade, 0),
                'percentage': pct(distribution.get(grade, 0), total_graded),
            }
            for grade in ['A+', 'A', 'B+', 'B', 'C', 'D', 'F']
        ],
        'departments': department_gpa(),
        'discrepancies': grade_discrepancies(),
    }


def grade_discrepancies(limit=5):
    """Courses with a large gap between continuous assessment and final exam."""
    rows = (
        Grade.objects.filter(use_components=True)
        .values('enrollment__course__id', 'enrollment__course__code', 'enrollment__course__name')
        .annotate(
            internal=Avg(F('assignment_marks') + F('midterm_marks')),
            final=Avg('final_marks'),
            count=Count('id'),
        )
    )
    items = []
    for row in rows:
        internal = float(row['internal'] or 0)
        final = float(row['final'] or 0)
        if not internal and not final:
            continue
        variance = (internal - final) / 50.0 * 100 if final else 0
        if abs(variance) < 10:
            continue
        items.append({
            'course_id': row['enrollment__course__id'],
            'course_code': row['enrollment__course__code'],
            'course_name': row['enrollment__course__name'],
            'internal_average': round(internal, 1),
            'final_average': round(final, 1),
            'variance': round(variance, 1),
            'cohort_size': row['count'],
        })
    items.sort(key=lambda row: abs(row['variance']), reverse=True)
    return items[:limit]


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def academic_report():
    summary = dashboard_summary()
    return {
        'summary': summary,
        'departments': department_gpa(),
        'grades': grade_statistics(),
        'attendance_trend': attendance_trend(30),
        'enrollment_trend': enrollment_trend(12),
    }


def finance_report():
    return {
        'summary': fee_statistics(),
        'composition': fee_composition(),
        'monthly_collections': monthly_collections(12),
        'top_outstanding': [
            {
                'student': fee.student.name,
                'roll_number': fee.student.roll_number,
                'invoice': fee.invoice_number,
                'balance': money(fee.outstanding_amount),
                'due_date': fee.due_date,
            }
            for fee in Fee.objects.filter(is_deleted=False).select_related('student').order_by('-due_date')[:20]
        ],
    }
