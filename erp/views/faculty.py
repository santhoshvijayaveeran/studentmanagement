"""Faculty module — directory, workload, CRUD, export."""

from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from erp import services
from erp.forms import FacultyForm
from erp.permissions import module_required
from erp.views.common import (
    apply_ordering,
    apply_search,
    csv_response,
    is_htmx,
    paginate,
    render_page,
)
from students.models import Department, Enrollment, Faculty, Student


def _filtered_queryset(request):
    qs = Faculty.objects.filter(is_deleted=False).select_related('user').prefetch_related('courses_taught')
    params = request.GET
    qs = apply_search(qs, params.get('search'), [
        'user__first_name', 'user__last_name', 'employee_id', 'specialization', 'qualification',
    ])
    if params.get('department'):
        qs = qs.filter(services.department_q('department', params['department']))
    if params.get('designation'):
        qs = qs.filter(designation=params['designation'])
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    if params.get('employment_type'):
        qs = qs.filter(employment_type=params['employment_type'])
    return apply_ordering(
        qs, params.get('ordering'),
        {'employee_id', 'created_at', 'rating', 'weekly_load_hours', 'user__first_name'},
        'user__first_name',
    )


def _stats(qs):
    total = qs.count()
    students = Student.objects.filter(is_deleted=False).count()
    return {
        'total': total,
        'full_time': qs.filter(employment_type='full_time').count(),
        'adjunct': qs.exclude(employment_type='full_time').count(),
        'active_today': qs.filter(status__in=['active', 'in_lecture', 'office_hours']).count(),
        'total_students': students,
        'ratio': round(students / total) if total else '—',
        'departments': [
            {
                'code': dept.code,
                'label': dept.name,
                'count': qs.filter(services.department_q('department', dept.code)).count(),
            }
            for dept in Department.objects.all().order_by('name')
        ],
        'designations': Faculty.DESIGNATION_CHOICES,
        'employment_types': Faculty.EMPLOYMENT_TYPE_CHOICES,
        'statuses': Faculty.WORK_STATUS_CHOICES,
    }


@module_required('faculty_members')
def faculty_list(request):
    qs = _filtered_queryset(request)
    stats = _stats(qs)
    page = paginate(request, qs, per_page=9)
    context = {
        'page_title': 'Faculty Directory',
        'page_obj': page,
        'faculty_members': page.object_list,
        'stats': stats,
        'filters': {
            'search': request.GET.get('search', ''),
            'department': request.GET.get('department', ''),
            'designation': request.GET.get('designation', ''),
            'status': request.GET.get('status', ''),
            'employment_type': request.GET.get('employment_type', ''),
        },
        'querystring': request.GET.urlencode(),
    }
    if is_htmx(request):
        return render(request, 'erp/faculty/_grid.html', context)
    return render_page(request, 'erp/faculty/list.html', 'faculty', **context)


@module_required('faculty_members')
def faculty_workload(request, pk):
    faculty = get_object_or_404(
        Faculty.objects.select_related('user').filter(is_deleted=False), pk=pk
    )
    courses = faculty.courses_taught.filter(is_deleted=False).select_related('department')
    enrollments = Enrollment.objects.filter(course__instructor=faculty, status='enrolled')
    return render_page(
        request, 'erp/faculty/workload.html', 'faculty',
        page_title=f'Workload · {faculty.user.get_full_name()}',
        faculty=faculty,
        courses=courses,
        total_courses=courses.count(),
        total_students=enrollments.values('student').distinct().count(),
        credits=sum(course.credits for course in courses),
    )


@module_required('faculty_members', 'create')
@require_http_methods(['GET', 'POST'])
def faculty_create(request):
    form = FacultyForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        faculty = form.save()
        services.record_activity(
            actor=request.user, module='faculty_members', action='create',
            description=f'Created faculty {faculty.user.get_full_name()} ({faculty.employee_id}).',
            target_type='Faculty', target_id=faculty.pk,
        )
        messages.success(request, f'{faculty.user.get_full_name()} added to faculty.')
        return redirect('erp_faculty')
    return render_page(
        request, 'erp/faculty/form.html', 'faculty',
        page_title='Add Faculty', form=form, mode='create',
    )


@module_required('faculty_members', 'update')
@require_http_methods(['GET', 'POST'])
def faculty_edit(request, pk):
    faculty = get_object_or_404(
        Faculty.objects.select_related('user').filter(is_deleted=False), pk=pk
    )
    form = FacultyForm(request.POST or None, instance=faculty)
    if request.method == 'POST' and form.is_valid():
        faculty = form.save()
        services.record_activity(
            actor=request.user, module='faculty_members', action='update',
            description=f'Updated faculty {faculty.user.get_full_name()} ({faculty.employee_id}).',
            target_type='Faculty', target_id=faculty.pk,
        )
        messages.success(request, 'Faculty record updated.')
        return redirect('erp_faculty_workload', pk=faculty.pk)
    return render_page(
        request, 'erp/faculty/form.html', 'faculty',
        page_title=f'Edit · {faculty.user.get_full_name()}',
        form=form, mode='edit', faculty=faculty,
    )


@module_required('faculty_members', 'delete')
@require_POST
def faculty_archive(request, pk):
    faculty = get_object_or_404(Faculty.objects.filter(is_deleted=False), pk=pk)
    faculty.is_deleted = True
    faculty.deleted_at = timezone.now()
    faculty.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
    services.record_activity(
        actor=request.user, module='faculty_members', action='delete',
        description=f'Archived faculty {faculty.user.get_full_name()} ({faculty.employee_id}).',
        target_type='Faculty', target_id=faculty.pk,
    )
    messages.success(request, 'Faculty member archived.')
    return redirect('erp_faculty')


@module_required('faculty_members', 'export')
def faculty_export(request):
    qs = _filtered_queryset(request)[:5000]
    rows = [
        [
            f.employee_id, f.user.get_full_name(), f.user.email, f.get_department_display(),
            f.get_designation_display(), f.get_employment_type_display(),
            f.specialization, f.office_location, f.office_hours, f.status,
        ]
        for f in qs
    ]
    return csv_response(
        f'faculty-{date.today()}.csv',
        ['Employee ID', 'Name', 'Email', 'Department', 'Designation', 'Employment',
         'Specialisation', 'Office', 'Office Hours', 'Status'],
        rows,
    )
