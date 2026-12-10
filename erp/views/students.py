"""Students module — list, dossier, transcript, CRUD, bulk actions, import/export."""

from __future__ import annotations

import csv
from datetime import date

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods, require_POST

from erp import services
from erp.forms import (
    BulkAdvisorForm,
    BulkNotifyForm,
    BulkStatusForm,
    StudentForm,
    StudentImportForm,
)
from erp.permissions import module_required, scope_students
from erp.views.common import (
    apply_ordering,
    apply_search,
    csv_response,
    is_htmx,
    paginate,
    render_page,
)
from students.models import Attendance, Department, Faculty, Fee, Grade, Student, Transcript


def _filtered_queryset(request):
    qs = Student.objects.filter(is_deleted=False).select_related('advisor__user', 'transcript')
    qs = scope_students(qs, request.user)
    params = request.GET
    qs = apply_search(qs, params.get('search'), ['name', 'roll_number', 'email', 'program', 'guardian_name'])
    if params.get('department'):
        qs = qs.filter(services.department_q('department', params['department']))
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    if params.get('year'):
        qs = qs.filter(current_year=params['year'])
    if params.get('batch'):
        qs = qs.filter(enrollment_year=params['batch'])
    if params.get('advisor'):
        qs = qs.filter(advisor_id=params['advisor'])
    gpa_sq = Transcript.objects.filter(student=OuterRef('pk')).values('cumulative_gpa')[:1]
    qs = qs.annotate(gpa_value=gpa_sq)
    qs = apply_ordering(
        qs, params.get('ordering'),
        {'name', 'roll_number', 'current_year', 'created_at', 'gpa_value', 'status'},
        '-created_at',
    )
    return qs


def _stats(request, qs):
    total = qs.count()
    by_status = {row['status']: row['count'] for row in qs.values('status').annotate(count=Count('id'))}
    batches = sorted({value for value in qs.values_list('enrollment_year', flat=True) if value})
    return {
        'total': total,
        'by_status': by_status,
        'batches': batches,
        'departments': Department.objects.all().order_by('name'),
        'advisors': Faculty.objects.filter(is_deleted=False).select_related('user'),
        'active': by_status.get('active', 0),
        'warning': by_status.get('warning', 0),
        'on_leave': by_status.get('on_leave', 0),
        'graduated': by_status.get('graduated', 0),
        'probation': by_status.get('probation', 0),
        'suspended': by_status.get('suspended', 0),
        'inactive': by_status.get('inactive', 0),
    }


@module_required('students')
def students_list(request):
    qs = _filtered_queryset(request)
    stats = _stats(request, qs)
    page = paginate(request, qs, per_page=10)
    services.student_metrics_map(list(page.object_list))
    context = {
        'page_title': 'Students Directory',
        'page_obj': page,
        'students': page.object_list,
        'stats': stats,
        'filters': {
            'search': request.GET.get('search', ''),
            'department': request.GET.get('department', ''),
            'batch': request.GET.get('batch', ''),
            'status': request.GET.get('status', ''),
            'ordering': request.GET.get('ordering', '-created_at'),
        },
        'querystring': request.GET.urlencode(),
    }
    if is_htmx(request):
        return render(request, 'erp/students/_table.html', context)
    return render_page(request, 'erp/students/list.html', 'students', **context)


@module_required('students')
def student_detail(request, pk):
    qs = scope_students(Student.objects.filter(is_deleted=False), request.user)
    student = get_object_or_404(qs.select_related('advisor__user', 'transcript'), pk=pk)
    enrollments = student.enrollments.select_related('course__instructor__user', 'grade').filter(
        status__in=['enrolled', 'completed']
    )
    fees = student.fees.filter(is_deleted=False).select_related('student')
    billed = sum((fee.amount or 0) for fee in fees)
    paid = sum((fee.paid_amount or 0) for fee in fees)
    records = Attendance.objects.filter(enrollment__student=student)
    total = records.count()
    present = records.filter(status__in=['present', 'late', 'excused']).count()
    return render_page(
        request, 'erp/students/detail.html', 'students',
        page_title=f'Student · {student.name}',
        student=student,
        enrollments=enrollments,
        fees=fees,
        fee_summary={
            'billed': billed, 'paid': paid, 'balance': max(billed - paid, 0), 'invoices': fees.count(),
        },
        attendance_summary={
            'total': total, 'present': present,
            'absent': records.filter(status='absent').count(),
            'percentage': round(present / total * 100, 1) if total else 0,
        },
    )


@module_required('students')
def student_transcript(request, pk):
    qs = scope_students(Student.objects.filter(is_deleted=False), request.user)
    student = get_object_or_404(qs, pk=pk)
    grades = Grade.objects.filter(enrollment__student=student).select_related('enrollment__course')
    transcript = getattr(student, 'transcript', None)
    return render_page(
        request, 'erp/students/transcript.html', 'students',
        page_title=f'Transcript · {student.name}',
        student=student, grades=grades, transcript=transcript,
    )


@module_required('students', 'create')
@require_http_methods(['GET', 'POST'])
def student_create(request):
    form = StudentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        student = form.save()
        services.record_activity(
            actor=request.user, module='students', action='create',
            description=f"Created student {student.name} ({student.roll_number}).",
            target_type='Student', target_id=student.pk,
        )
        messages.success(request, f'Student {student.name} enrolled successfully.')
        return redirect('erp_student_detail', pk=student.pk)
    return render_page(
        request, 'erp/students/form.html', 'students',
        page_title='Enroll New Student', form=form, mode='create',
    )


@module_required('students', 'update')
@require_http_methods(['GET', 'POST'])
def student_edit(request, pk):
    qs = scope_students(Student.objects.filter(is_deleted=False), request.user)
    student = get_object_or_404(qs, pk=pk)
    form = StudentForm(request.POST or None, instance=student)
    if request.method == 'POST' and form.is_valid():
        student = form.save()
        services.record_activity(
            actor=request.user, module='students', action='update',
            description=f"Updated student {student.name} ({student.roll_number}).",
            target_type='Student', target_id=student.pk,
        )
        messages.success(request, 'Student record updated.')
        return redirect('erp_student_detail', pk=student.pk)
    return render_page(
        request, 'erp/students/form.html', 'students',
        page_title=f'Edit · {student.name}', form=form, mode='edit', student=student,
    )


@module_required('students', 'delete')
@require_POST
def student_archive(request, pk):
    qs = scope_students(Student.objects.filter(is_deleted=False), request.user)
    student = get_object_or_404(qs, pk=pk)
    student.is_deleted = True
    student.deleted_at = timezone.now()
    student.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
    services.record_activity(
        actor=request.user, module='students', action='delete',
        description=f"Archived student {student.name} ({student.roll_number}).",
        target_type='Student', target_id=student.pk,
    )
    messages.success(request, f'{student.name} archived.')
    return redirect('erp_students')


@module_required('students', 'update')
@require_POST
def students_bulk(request):
    ids = request.POST.getlist('ids')
    action = request.POST.get('action')
    students = Student.objects.filter(pk__in=ids, is_deleted=False)
    allowed = scope_students(students, request.user)
    if allowed.count() != len(set(ids)):
        messages.error(request, 'One or more selected students are outside your scope.')
        return redirect('erp_students')

    if action == 'notify':
        form = BulkNotifyForm(request.POST)
        if form.is_valid():
            count = 0
            for student in allowed.select_related('user'):
                if student.user_id and services.notify_user_safe(
                    student.user, form.cleaned_data['title'], form.cleaned_data['message']
                ):
                    count += 1
            services.record_activity(
                actor=request.user, module='students', action='notify',
                description=f'Queued a notification to {count} student(s).',
            )
            messages.success(request, f'Notification sent to {count} student(s).')
        else:
            messages.error(request, 'Provide a title and message for the notification.')
    elif action == 'assign_advisor':
        form = BulkAdvisorForm(request.POST)
        if form.is_valid():
            advisor = form.cleaned_data['advisor']
            updated = allowed.update(advisor=advisor)
            services.record_activity(
                actor=request.user, module='students', action='assign_advisor',
                description=f"Assigned {advisor.user.get_full_name()} as advisor to {updated} student(s).",
            )
            messages.success(request, f'Advisor assigned to {updated} student(s).')
        else:
            messages.error(request, 'Select a valid advisor.')
    elif action == 'generate_transcripts':
        generated = 0
        with transaction.atomic():
            for student in allowed:
                transcript, _ = Transcript.objects.get_or_create(student=student)
                transcript.update_transcript()
                generated += 1
        services.record_activity(
            actor=request.user, module='students', action='transcripts',
            description=f'Regenerated {generated} transcript(s).',
        )
        messages.success(request, f'{generated} transcript(s) regenerated.')
    elif action == 'change_status':
        form = BulkStatusForm(request.POST)
        if form.is_valid():
            updated = allowed.update(status=form.cleaned_data['status'])
            messages.success(request, f'Status updated for {updated} student(s).')
        else:
            messages.error(request, 'Invalid student status.')
    else:
        messages.error(request, 'Unsupported bulk action.')
    return redirect('erp_students')


@module_required('students', 'create')
@require_http_methods(['GET', 'POST'])
def students_import(request):
    form = StudentImportForm(request.POST or None, request.FILES or None)
    result = None
    if request.method == 'POST' and form.is_valid():
        upload = form.cleaned_data['file']
        try:
            decoded = upload.read().decode('utf-8-sig').splitlines()
        except UnicodeDecodeError:
            messages.error(request, 'The file must be UTF-8 encoded.')
        else:
            reader = csv.DictReader(decoded)
            created, skipped = 0, 0
            with transaction.atomic():
                for row in reader:
                    roll = (row.get('roll_number') or '').strip()
                    if not roll or Student.objects.filter(roll_number=roll).exists():
                        skipped += 1
                        continue
                    Student.objects.create(
                        name=(row.get('name') or roll).strip(),
                        roll_number=roll,
                        email=(row.get('email') or f'{slugify(roll)}@nexus.edu').strip(),
                        phone=(row.get('phone') or '').strip(),
                        department=services.legacy_department_code(
                            (row.get('department') or 'cse').strip()
                        ),
                        date_of_birth=row.get('date_of_birth') or '2000-01-01',
                        enrollment_year=int(row.get('enrollment_year') or timezone.now().year),
                        program=(row.get('program') or '').strip(),
                    )
                    created += 1
            result = {'created': created, 'skipped': skipped}
            messages.success(request, f'Import complete · {created} created, {skipped} skipped.')
            services.record_activity(
                actor=request.user, module='students', action='import',
                description=f'Imported {created} student record(s) ({skipped} skipped).',
            )
    return render_page(
        request, 'erp/students/import.html', 'students',
        page_title='Import Student Records', form=form, result=result,
    )


@module_required('students', 'export')
def students_export(request):
    qs = _filtered_queryset(request)[:5000]
    rows = [
        [
            s.roll_number, s.name, s.email, s.get_department_display(), s.program,
            s.current_year, s.status, s.phone,
        ]
        for s in qs
    ]
    services.record_activity(
        actor=request.user, module='students', action='export',
        description=f'Exported {len(rows)} student record(s) to CSV.',
    )
    return csv_response(
        f'students-{date.today()}.csv',
        ['Roll Number', 'Name', 'Email', 'Department', 'Program', 'Year', 'Status', 'Phone'],
        rows,
    )
