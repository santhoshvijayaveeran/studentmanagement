"""Reports and audit-trail views."""

from __future__ import annotations

from datetime import date

from django.db.models import Q
from django.urls import reverse

from erp import services
from erp.permissions import module_required
from erp.views.common import csv_response, paginate, render_page
from students.models import ActivityLog


@module_required('reports')
def reports_page(request):
    academic = services.academic_report()
    finance = services.finance_report()
    return render_page(
        request, 'erp/reports/index.html', 'reports',
        page_title='Reports & Analytics',
        academic=academic,
        finance=finance,
        benchmark=3.40,
    )


@module_required('reports', 'export')
def reports_export(request):
    kind = request.GET.get('kind', 'academic')
    if kind == 'finance':
        report = services.finance_report()
        rows = [
            [row['student'], row['roll_number'], row['invoice'], row['balance'], row['due_date']]
            for row in report['top_outstanding']
        ]
        return csv_response(
            f'finance-report-{date.today()}.csv',
            ['Student', 'Roll', 'Invoice', 'Balance', 'Due'], rows,
        )
    report = services.academic_report()
    rows = [
        [dept['code'], dept['name'], dept['gpa'], dept['student_count'], dept['share']]
        for dept in report['departments']
    ]
    return csv_response(
        f'academic-report-{date.today()}.csv',
        ['Code', 'Department', 'GPA', 'Students', 'Share %'], rows,
    )


@module_required('reports')
def activity_log(request):
    qs = ActivityLog.objects.select_related('actor')
    if request.GET.get('module'):
        qs = qs.filter(module=request.GET['module'])
    if request.GET.get('search'):
        term = request.GET['search']
        qs = qs.filter(Q(description__icontains=term) | Q(action__icontains=term))
    page = paginate(request, qs.order_by('-created_at'), per_page=25)
    modules = (
        ActivityLog.objects.values_list('module', flat=True).distinct().order_by('module')
    )
    return render_page(
        request, 'erp/reports/activity.html', 'reports',
        page_title='Audit Trail', page_obj=page, logs=page.object_list,
        modules=modules,
        filters={'module': request.GET.get('module', ''), 'search': request.GET.get('search', '')},
    )
