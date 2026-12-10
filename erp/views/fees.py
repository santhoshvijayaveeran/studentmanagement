"""Fees module — invoices, payments, waivers, batch billing, export."""

from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from erp import services
from erp.forms import BatchInvoiceForm, FeeForm, PaymentForm, WaiverForm
from erp.permissions import module_required, scope_fees, scope_payments
from erp.views.common import (
    apply_ordering,
    apply_search,
    csv_response,
    is_htmx,
    paginate,
    render_page,
)
from students.models import Department, Fee, Payment, Student


def _filtered_queryset(request):
    qs = Fee.objects.filter(is_deleted=False).select_related('student').prefetch_related('payments')
    qs = scope_fees(qs, request.user)
    params = request.GET
    qs = apply_search(qs, params.get('search'), [
        'invoice_number', 'student__name', 'student__roll_number', 'description',
    ])
    if params.get('status'):
        qs = qs.filter(payment_status=params['status'])
    if params.get('fee_type'):
        qs = qs.filter(fee_type=params['fee_type'])
    if params.get('department'):
        qs = qs.filter(services.department_q('student__department', params['department']))
    if params.get('year'):
        qs = qs.filter(year=params['year'])
    if params.get('semester'):
        qs = qs.filter(semester=params['semester'])
    if params.get('student'):
        qs = qs.filter(student_id=params['student'])
    return apply_ordering(
        qs, params.get('ordering'),
        {'due_date', 'amount', 'paid_amount', 'created_at'},
        '-due_date',
    )


def _stats(qs):
    billed = qs.aggregate(total=Sum('amount'))['total'] or 0
    paid = qs.aggregate(total=Sum('paid_amount'))['total'] or 0
    status_counts = {
        row['payment_status']: row['count']
        for row in qs.values('payment_status').annotate(count=Count('id'))
    }
    return {
        'billed': services.money(billed),
        'collected': services.money(paid),
        'outstanding': services.money(max(billed - paid, 0)),
        'collection_rate': services.pct(paid, billed),
        'status_counts': status_counts,
        'impacted_students': qs.filter(
            payment_status__in=['pending', 'partial', 'overdue']
        ).values('student').distinct().count(),
        'scholarship_count': qs.filter(payment_status='waived').count(),
        'scholarship_total': services.money(
            qs.filter(payment_status='waived').aggregate(total=Sum('amount'))['total'] or 0
        ),
        'composition': [
            {
                'key': row['fee_type'],
                'label': dict(Fee.FEE_TYPE_CHOICES).get(row['fee_type'], row['fee_type']),
                'total': services.money(row['total']),
                'share': services.pct(row['total'], billed or 1),
            }
            for row in qs.values('fee_type').annotate(total=Sum('amount')).order_by('-total')
        ],
        'monthly_collections': services.monthly_collections(),
        'recent_payments': Payment.objects.select_related('fee__student').filter(
            fee__in=qs
        ).order_by('-paid_at')[:8],
        'departments': Department.objects.all().order_by('name'),
        'statuses': Fee.PAYMENT_STATUS,
        'fee_types': Fee.FEE_TYPE_CHOICES,
        'years': sorted({value for value in Fee.objects.values_list('year', flat=True) if value}, reverse=True),
    }


@module_required('fees')
def fees_list(request):
    qs = _filtered_queryset(request)
    stats = _stats(qs)
    page = paginate(request, qs, per_page=10)
    collections = stats['monthly_collections']
    collection_max = max(collections['values'] + [1])
    monthly_rows = [
        {'label': label, 'value': value, 'width': round(value / collection_max * 100)}
        for label, value in zip(collections['labels'], collections['values'])
    ]
    context = {
        'page_title': 'Fees & Accounts',
        'page_obj': page,
        'invoices': page.object_list,
        'stats': stats,
        'filters': {
            'search': request.GET.get('search', ''),
            'status': request.GET.get('status', ''),
            'fee_type': request.GET.get('fee_type', ''),
            'department': request.GET.get('department', ''),
            'year': request.GET.get('year', ''),
        },
        'querystring': request.GET.urlencode(),
        'max_fee': collection_max,
        'monthly_rows': monthly_rows,
    }
    if is_htmx(request):
        return render(request, 'erp/fees/_table.html', context)
    return render_page(request, 'erp/fees/list.html', 'fees', **context)


@module_required('fees')
def invoice_detail(request, pk):
    qs = scope_fees(Fee.objects.filter(is_deleted=False), request.user)
    invoice = get_object_or_404(qs.select_related('student'), pk=pk)
    return render_page(
        request, 'erp/fees/detail.html', 'fees',
        page_title=f'Invoice · {invoice.invoice_number}',
        invoice=invoice,
        payments=invoice.payments.select_related('recorded_by').order_by('-paid_at'),
        payment_form=PaymentForm(),
    )


@module_required('fees', 'create')
@require_http_methods(['GET', 'POST'])
def invoice_create(request):
    form = FeeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        invoice = form.save()
        services.record_activity(
            actor=request.user, module='fees', action='create',
            description=f'Created invoice {invoice.invoice_number} for {invoice.student.name}.',
            target_type='Fee', target_id=invoice.pk,
        )
        messages.success(request, f'Invoice {invoice.invoice_number} created.')
        return redirect('erp_invoice_detail', pk=invoice.pk)
    return render_page(
        request, 'erp/fees/form.html', 'fees',
        page_title='New Invoice', form=form, mode='create',
    )


@module_required('fees', 'update')
@require_http_methods(['GET', 'POST'])
def invoice_edit(request, pk):
    invoice = get_object_or_404(Fee.objects.filter(is_deleted=False), pk=pk)
    form = FeeForm(request.POST or None, instance=invoice)
    if request.method == 'POST' and form.is_valid():
        invoice = form.save()
        messages.success(request, 'Invoice updated.')
        return redirect('erp_invoice_detail', pk=invoice.pk)
    return render_page(
        request, 'erp/fees/form.html', 'fees',
        page_title=f'Edit · {invoice.invoice_number}', form=form, mode='edit', invoice=invoice,
    )


@module_required('fees', 'create')
@require_POST
def invoice_pay(request, pk):
    qs = scope_fees(Fee.objects.filter(is_deleted=False), request.user)
    invoice = get_object_or_404(qs, pk=pk)
    form = PaymentForm(request.POST)
    if form.is_valid():
        services.record_payment(
            fee=invoice,
            amount=form.cleaned_data['amount'],
            method=form.cleaned_data['method'],
            reference=form.cleaned_data['reference'],
            notes=form.cleaned_data['notes'],
            actor=request.user,
        )
        messages.success(request, 'Payment recorded.')
    else:
        messages.error(request, 'Payment could not be recorded. Check the amount and method.')
    return redirect('erp_invoice_detail', pk=invoice.pk)


@module_required('fees', 'approve')
@require_POST
def invoice_waive(request, pk):
    invoice = get_object_or_404(Fee.objects.filter(is_deleted=False), pk=pk)
    form = WaiverForm(request.POST)
    reason = form.cleaned_data['reason'] if form.is_valid() else ''
    invoice.payment_status = 'waived'
    invoice.remarks = reason or 'Scholarship waiver approved.'
    invoice.save(update_fields=['payment_status', 'remarks', 'updated_at'])
    services.record_activity(
        actor=request.user, module='fees', action='waive',
        description=f'Waived invoice {invoice.invoice_number} for {invoice.student.name}.',
        target_type='Fee', target_id=invoice.pk,
    )
    messages.success(request, 'Invoice waived.')
    return redirect('erp_invoice_detail', pk=invoice.pk)


@module_required('fees', 'update')
@require_POST
def invoice_remind(request, pk):
    invoice = get_object_or_404(Fee.objects.filter(is_deleted=False), pk=pk)
    if invoice.student.user_id:
        services.notify_user_safe(
            invoice.student.user,
            'Fee reminder',
            f"Invoice {invoice.invoice_number} has an outstanding balance of "
            f"${invoice.outstanding_amount:,.2f}, due {invoice.due_date}.",
            'FEE',
        )
        messages.success(request, 'Reminder queued.')
    else:
        messages.warning(request, 'Student has no portal account; reminder not queued.')
    return redirect('erp_invoice_detail', pk=invoice.pk)


@module_required('fees', 'create')
@require_http_methods(['GET', 'POST'])
def batch_invoice(request):
    form = BatchInvoiceForm(request.POST or None, initial={'year': timezone.now().year})
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        students = Student.objects.filter(is_deleted=False, status__in=['active', 'warning'])
        if data.get('department'):
            students = students.filter(
                services.department_q('department', data['department'])
            )
        created, skipped = 0, 0
        with transaction.atomic():
            for student in students:
                exists = Fee.objects.filter(
                    student=student, fee_type=data['fee_type'],
                    semester=data['semester'], year=data['year'],
                ).exists()
                if exists:
                    skipped += 1
                    continue
                Fee.objects.create(
                    student=student,
                    fee_type=data['fee_type'],
                    amount=data['amount'],
                    due_date=data['due_date'],
                    semester=data['semester'],
                    year=data['year'],
                    description=data.get('description') or (
                        f"{data['fee_type'].title()} fee · Semester {data['semester']}"
                    ),
                )
                created += 1
        services.record_activity(
            actor=request.user, module='fees', action='batch_invoice',
            description=f"Batch invoicing created {created} invoice(s) for semester "
                        f"{data['semester']} {data['year']}.",
        )
        messages.success(request, f'{created} invoice(s) created, {skipped} skipped.')
        return redirect('erp_fees')
    return render_page(
        request, 'erp/fees/batch.html', 'fees',
        page_title='Batch Invoicing', form=form,
    )


@module_required('fees')
def payments_list(request):
    qs = scope_payments(
        Payment.objects.select_related('fee__student', 'recorded_by'), request.user
    )
    if request.GET.get('status'):
        qs = qs.filter(status=request.GET['status'])
    if request.GET.get('fee'):
        qs = qs.filter(fee_id=request.GET['fee'])
    qs = apply_search(qs, request.GET.get('search'), [
        'receipt_number', 'reference', 'fee__student__name',
    ]).order_by('-paid_at')
    page = paginate(request, qs, per_page=15)
    return render_page(
        request, 'erp/fees/payments.html', 'fees',
        page_title='Payments', page_obj=page, payments=page.object_list,
        filters={'search': request.GET.get('search', ''), 'status': request.GET.get('status', '')},
        statuses=Payment.STATUS_CHOICES,
    )


@module_required('fees', 'export')
def fees_export(request):
    qs = _filtered_queryset(request)[:5000]
    rows = [
        [
            f.invoice_number, f.student.name, f.student.roll_number,
            f.student.get_department_display(), f.get_fee_type_display(),
            f.amount, f.paid_amount, f.outstanding_amount, f.get_payment_status_display(),
            f.due_date,
        ]
        for f in qs
    ]
    return csv_response(
        f'invoices-{date.today()}.csv',
        ['Invoice', 'Student', 'Roll', 'Department', 'Category', 'Billed', 'Paid',
         'Balance', 'Status', 'Due'],
        rows,
    )
