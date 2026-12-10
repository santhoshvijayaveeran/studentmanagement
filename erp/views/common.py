"""Shared helpers for the native Django ERP views."""

from __future__ import annotations

import csv

from django.core.paginator import EmptyPage, Paginator
from django.http import HttpResponse
from django.shortcuts import render

from erp import services
from erp.permissions import permission_matrix


PER_PAGE = 10


def base_context(request, page, **extra):
    """Common context consumed by the console shell."""
    return {
        'erp_page': page,
        'current_user': request.user,
        'permissions': permission_matrix(request.user),
        'current_term': services.current_term(),
        **extra,
    }


def render_page(request, template, page, **extra):
    return render(request, template, base_context(request, page, **extra))


def is_htmx(request):
    return request.headers.get('HX-Request') == 'true'


def paginate(request, queryset, per_page=PER_PAGE):
    paginator = Paginator(queryset, per_page)
    number = request.GET.get('page') or 1
    try:
        page = paginator.page(number)
    except EmptyPage:
        page = paginator.page(paginator.num_pages or 1)
    except Exception:
        page = paginator.page(1)
    return page


def csv_response(filename, header, rows):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def apply_search(queryset, term, fields):
    term = (term or '').strip()
    if not term:
        return queryset
    from django.db.models import Q

    query = Q()
    for field in fields:
        query |= Q(**{f'{field}__icontains': term})
    return queryset.filter(query)


def apply_ordering(queryset, value, allowed, default):
    value = (value or '').strip()
    if value.lstrip('-') in allowed:
        return queryset.order_by(value)
    return queryset.order_by(default)
