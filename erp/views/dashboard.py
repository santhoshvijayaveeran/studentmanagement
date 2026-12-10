"""Executive dashboard (server rendered)."""

from __future__ import annotations

from erp import services
from erp.permissions import module_required
from erp.views.common import render_page


@module_required('dashboard')
def dashboard(request):
    overview = services.dashboard_overview()
    summary = overview['summary']
    max_trend = max(overview['enrollment_trend']['values'] + overview['attendance_trend']['values'] + [1])
    max_fee = max(overview['monthly_collections']['values'] + [1])
    monthly_rows = [
        {'label': label, 'value': value, 'width': round(value / max_fee * 100)}
        for label, value in zip(
            overview['monthly_collections']['labels'], overview['monthly_collections']['values']
        )
    ]
    return render_page(
        request,
        'erp/dashboard.html',
        'dashboard',
        page_title='Executive Dashboard',
        overview=overview,
        summary=summary,
        max_trend=max_trend,
        max_fee=max_fee,
        monthly_rows=monthly_rows,
        benchmark=3.40,
    )
