"""Grades module — gradebook, batch entry, moderation, publishing, export."""

from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from erp import services
from erp.forms import GradeBatchEntryForm, GradeForm
from erp.permissions import module_required, normalize_role, scope_grades
from erp.views.common import (
    apply_ordering,
    apply_search,
    csv_response,
    is_htmx,
    paginate,
    render_page,
)
from students.models import Course, Department, Enrollment, Grade, Transcript


GRADE_ORDER = ['A+', 'A', 'B+', 'B', 'C', 'D', 'F']


def _filtered_queryset(request):
    qs = Grade.objects.select_related(
        'enrollment__student', 'enrollment__course__department', 'moderated_by'
    )
    qs = scope_grades(qs, request.user)
    params = request.GET
    qs = apply_search(qs, params.get('search'), [
        'enrollment__student__name', 'enrollment__student__roll_number',
        'enrollment__course__code', 'enrollment__course__name',
    ])
    if params.get('course'):
        qs = qs.filter(enrollment__course_id=params['course'])
    if params.get('course_code'):
        qs = qs.filter(enrollment__course__code=params['course_code'])
    if params.get('department'):
        qs = qs.filter(services.department_q('enrollment__course__department__code', params['department']))
    if params.get('grade'):
        qs = qs.filter(grade=params['grade'])
    if params.get('moderation_status'):
        qs = qs.filter(moderation_status=params['moderation_status'])
    if params.get('released') in ('true', 'false'):
        qs = qs.filter(released=params['released'] == 'true')
    if params.get('semester'):
        qs = qs.filter(enrollment__course__semester=params['semester'])
    if params.get('term'):
        qs = qs.filter(enrollment__semester_year=params['term'])
    return apply_ordering(
        qs, params.get('ordering'),
        {'percentage', 'grade', 'updated_at', 'enrollment__course__code'},
        '-updated_at',
    )


def _stats(qs):
    total = qs.count()
    distribution = {
        row['grade']: row['count'] for row in qs.values('grade').annotate(count=Count('id'))
    }
    stats = services.grade_statistics()
    stats['records'] = total
    stats['distribution'] = [
        {
            'grade': grade,
            'count': distribution.get(grade, 0),
            'percentage': services.pct(distribution.get(grade, 0), total or 1),
        }
        for grade in GRADE_ORDER
    ]
    stats['department_gpa'] = stats.pop('departments', [])
    stats['submitted'] = qs.filter(released=True).count()
    stats['pending_moderation'] = qs.exclude(moderation_status='verified').count()
    stats['discrepancies'] = services.grade_discrepancies()
    return stats


@module_required('grades')
def grades_list(request):
    qs = _filtered_queryset(request)
    stats = _stats(qs)
    page = paginate(request, qs, per_page=10)
    context = {
        'page_title': 'Grades & Assessment',
        'page_obj': page,
        'grades': page.object_list,
        'stats': stats,
        'courses': Course.objects.filter(is_deleted=False).order_by('code'),
        'departments': Department.objects.all().order_by('name'),
        'grade_choices': Grade.GRADE_CHOICES,
        'moderation_choices': Grade.MODERATION_CHOICES,
        'max_distribution': max([row['percentage'] for row in stats['distribution']] + [1]),
        'filters': {
            'search': request.GET.get('search', ''),
            'course': request.GET.get('course', ''),
            'department': request.GET.get('department', ''),
            'grade': request.GET.get('grade', ''),
            'moderation_status': request.GET.get('moderation_status', ''),
            'released': request.GET.get('released', ''),
        },
        'querystring': request.GET.urlencode(),
    }
    if is_htmx(request):
        return render(request, 'erp/grades/_table.html', context)
    return render_page(request, 'erp/grades/list.html', 'grades', **context)


@module_required('grades', 'update')
@require_http_methods(['GET', 'POST'])
def grade_edit(request, pk):
    qs = scope_grades(Grade.objects.select_related('enrollment__student', 'enrollment__course'), request.user)
    grade = get_object_or_404(qs, pk=pk)
    form = GradeForm(request.POST or None, instance=grade)
    if request.method == 'POST' and form.is_valid():
        grade = form.save()
        transcript = getattr(grade.enrollment.student, 'transcript', None)
        if transcript and grade.released:
            transcript.update_transcript()
        services.record_activity(
            actor=request.user, module='grades', action='update',
            description=f'Updated marks for {grade.enrollment.student.name} in '
                        f'{grade.enrollment.course.code}.',
            target_type='Grade', target_id=grade.pk,
        )
        messages.success(request, 'Grade record updated.')
        return redirect('erp_grades')
    return render_page(
        request, 'erp/grades/form.html', 'grades',
        page_title=f'Edit · {grade.enrollment.student.name}',
        form=form, grade=grade,
    )


@module_required('grades', 'update')
@require_http_methods(['GET', 'POST'])
def grade_batch_entry(request):
    course_id = request.POST.get('course') or request.GET.get('course')
    course = None
    enrollments = Enrollment.objects.none()
    if course_id:
        course = get_object_or_404(Course.objects.filter(is_deleted=False), pk=course_id)
        enrollments = (
            Enrollment.objects.filter(course=course, status='enrolled')
            .select_related('student')
        )
        if normalize_role(request.user) == 'faculty':
            faculty = getattr(request.user, 'faculty_profile', None)
            if not faculty or course.instructor_id != faculty.id:
                messages.error(request, 'You can only grade your own courses.')
                return redirect('erp_grades')
    form = GradeBatchEntryForm(
        request.POST or None, enrollments=enrollments,
        initial={} if request.method == 'POST' else None,
    )
    if request.method == 'POST' and 'course' in request.POST and form.is_valid():
        created, updated = form.save(actor=request.user)
        services.record_activity(
            actor=request.user, module='grades', action='batch_entry',
            description=f'Batch grade entry touched {created + updated} record(s) in {course.code}.',
        )
        messages.success(request, f'Grades saved · {created} created, {updated} updated.')
        return redirect('erp_grades')
    return render_page(
        request, 'erp/grades/batch.html', 'grades',
        page_title='Batch Grade Entry',
        form=form, course=course, courses=Course.objects.filter(is_deleted=False).order_by('code'),
        enrollments=enrollments,
    )


@module_required('grades', 'approve')
@require_POST
def grade_moderate(request):
    ids = request.POST.getlist('ids')
    decision = request.POST.get('decision') or 'verified'
    valid = {choice[0] for choice in Grade.MODERATION_CHOICES}
    if decision not in valid:
        messages.error(request, 'Invalid moderation status.')
        return redirect('erp_grades')
    qs = _filtered_queryset(request).filter(pk__in=ids)
    updated = qs.update(
        moderation_status=decision,
        moderated_by=request.user,
        moderated_at=timezone.now(),
    )
    services.record_activity(
        actor=request.user, module='grades', action='moderate',
        description=f"Set moderation status '{decision}' on {updated} grade record(s).",
    )
    messages.success(request, f'Moderation saved for {updated} record(s).')
    return redirect('erp_grades')


@module_required('grades', 'approve')
@require_POST
def grade_publish(request):
    course_id = request.POST.get('course')
    qs = _filtered_queryset(request)
    if course_id:
        qs = qs.filter(enrollment__course_id=course_id)
    qs = qs.filter(moderation_status='verified')
    student_ids = list(
        qs.values_list('enrollment__student_id', flat=True).distinct()
    )
    with transaction.atomic():
        updated = qs.update(released=True, released_date=timezone.now())
        for transcript in Transcript.objects.filter(student_id__in=student_ids):
            transcript.update_transcript()
    services.record_activity(
        actor=request.user, module='grades', action='publish',
        description=f'Published {updated} grade record(s).',
    )
    messages.success(request, f'{updated} result(s) published.')
    return redirect('erp_grades')


@module_required('grades', 'export')
def grades_export(request):
    qs = _filtered_queryset(request)[:5000]
    rows = [
        [
            g.enrollment.student.roll_number, g.enrollment.student.name,
            g.enrollment.course.code, g.assignment_marks, g.midterm_marks,
            g.lab_marks, g.final_marks, g.total_marks, g.grade,
            g.get_moderation_status_display(),
        ]
        for g in qs
    ]
    return csv_response(
        f'grades-{date.today()}.csv',
        ['Roll', 'Student', 'Course', 'Assignment', 'Midterm', 'Lab', 'Final',
         'Total', 'Grade', 'Moderation'],
        rows,
    )
