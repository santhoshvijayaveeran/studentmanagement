"""Courses module — catalog, roster, gradesheet, CRUD, export."""

from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from erp import services
from erp.forms import CourseForm
from erp.permissions import module_required, scope_courses
from erp.views.common import (
    apply_ordering,
    apply_search,
    csv_response,
    is_htmx,
    paginate,
    render_page,
)
from students.models import Course, Department, Faculty, Grade


def _filtered_queryset(request):
    qs = (
        Course.objects.filter(is_deleted=False)
        .select_related('department', 'instructor__user')
        .annotate(enrolled_count_value=Count('enrollments', filter=Q(enrollments__status='enrolled')))
    )
    qs = scope_courses(qs, request.user)
    params = request.GET
    qs = apply_search(qs, params.get('search'), ['code', 'name', 'description', 'prerequisite'])
    if params.get('department'):
        qs = qs.filter(services.department_q('department__code', params['department']))
    if params.get('credits'):
        qs = qs.filter(credits=params['credits'])
    if params.get('course_type'):
        qs = qs.filter(course_type=params['course_type'])
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    if params.get('semester'):
        qs = qs.filter(semester=params['semester'])
    if params.get('academic_year'):
        qs = qs.filter(academic_year=params['academic_year'])
    availability = params.get('availability')
    if availability == 'open':
        qs = qs.filter(enrolled_count_value__lt=F('capacity'))
    elif availability == 'almost_full':
        qs = qs.filter(enrolled_count_value__gte=F('capacity') * 0.9).filter(
            enrolled_count_value__lt=F('capacity')
        )
    elif availability == 'full':
        qs = qs.filter(enrolled_count_value__gte=F('capacity'))
    return apply_ordering(
        qs, params.get('ordering'),
        {'code', 'name', 'credits', 'capacity', 'created_at'},
        'code',
    )


def _stats(qs):
    total = qs.count()
    return {
        'total_courses': total,
        'total_credits': sum(course.credits for course in qs),
        'lab_courses': qs.filter(is_lab=True).count(),
        'open_seats': sum(
            max(course.capacity - getattr(course, 'enrolled_count_value', 0), 0) for course in qs
        ),
        'departments': Department.objects.all().order_by('name'),
        'course_types': Course.COURSE_TYPE_CHOICES,
        'statuses': Course.STATUS_CHOICES,
        'semesters': Course.SEMESTER_CHOICES,
    }


@module_required('courses')
def courses_list(request):
    qs = _filtered_queryset(request)
    stats = _stats(qs)
    page = paginate(request, qs, per_page=8)
    context = {
        'page_title': 'Courses & Curriculum',
        'page_obj': page,
        'courses': page.object_list,
        'stats': stats,
        'filters': {
            'search': request.GET.get('search', ''),
            'department': request.GET.get('department', ''),
            'credits': request.GET.get('credits', ''),
            'course_type': request.GET.get('course_type', ''),
            'status': request.GET.get('status', ''),
            'availability': request.GET.get('availability', ''),
        },
        'querystring': request.GET.urlencode(),
    }
    if is_htmx(request):
        return render(request, 'erp/courses/_grid.html', context)
    return render_page(request, 'erp/courses/list.html', 'courses', **context)


@module_required('courses')
def course_detail(request, pk):
    qs = scope_courses(Course.objects.filter(is_deleted=False), request.user)
    course = get_object_or_404(qs.select_related('department', 'instructor__user'), pk=pk)
    roster = course.enrollments.select_related('student').filter(status='enrolled')
    grades = Grade.objects.filter(enrollment__course=course).select_related(
        'enrollment__student', 'enrollment__course'
    )
    return render_page(
        request, 'erp/courses/detail.html', 'courses',
        page_title=f'Course · {course.code}',
        course=course, roster=roster, grades=grades,
        enrolled_count=roster.count(),
        fill_percentage=course.fill_percentage,
    )


@module_required('courses', 'create')
@require_http_methods(['GET', 'POST'])
def course_create(request):
    form = CourseForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        course = form.save()
        services.record_activity(
            actor=request.user, module='courses', action='create',
            description=f'Created course {course.code} — {course.name}.',
            target_type='Course', target_id=course.pk,
        )
        messages.success(request, f'Course {course.code} created.')
        return redirect('erp_course_detail', pk=course.pk)
    return render_page(
        request, 'erp/courses/form.html', 'courses',
        page_title='Add Course', form=form, mode='create',
    )


@module_required('courses', 'update')
@require_http_methods(['GET', 'POST'])
def course_edit(request, pk):
    course = get_object_or_404(Course.objects.filter(is_deleted=False), pk=pk)
    form = CourseForm(request.POST or None, instance=course)
    if request.method == 'POST' and form.is_valid():
        course = form.save()
        services.record_activity(
            actor=request.user, module='courses', action='update',
            description=f'Updated course {course.code} — {course.name}.',
            target_type='Course', target_id=course.pk,
        )
        messages.success(request, 'Course updated.')
        return redirect('erp_course_detail', pk=course.pk)
    return render_page(
        request, 'erp/courses/form.html', 'courses',
        page_title=f'Edit · {course.code}', form=form, mode='edit', course=course,
    )


@module_required('courses', 'delete')
@require_POST
def course_archive(request, pk):
    course = get_object_or_404(Course.objects.filter(is_deleted=False), pk=pk)
    course.is_deleted = True
    course.deleted_at = timezone.now()
    course.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
    services.record_activity(
        actor=request.user, module='courses', action='delete',
        description=f'Archived course {course.code}.', target_type='Course', target_id=course.pk,
    )
    messages.success(request, f'Course {course.code} archived.')
    return redirect('erp_courses')


@module_required('courses', 'export')
def courses_export(request):
    qs = _filtered_queryset(request)[:5000]
    rows = [
        [
            c.code, c.name, c.department.code if c.department_id else '',
            c.get_course_type_display(), c.credits, c.semester, c.academic_year,
            getattr(c, 'enrolled_count_value', 0), c.capacity,
            c.instructor.user.get_full_name() if c.instructor_id else '',
            c.room, c.schedule,
        ]
        for c in qs
    ]
    services.record_activity(
        actor=request.user, module='courses', action='export',
        description=f'Exported {len(rows)} course(s) to CSV.',
    )
    return csv_response(
        f'courses-{date.today()}.csv',
        ['Code', 'Title', 'Department', 'Type', 'Credits', 'Semester', 'Year',
         'Enrolled', 'Capacity', 'Instructor', 'Room', 'Schedule'],
        rows,
    )
