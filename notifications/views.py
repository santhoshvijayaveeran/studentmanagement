"""Server-rendered notification center integrated with the existing UI."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from students.decorators import role_required

from .models import EmailLog, Notification, NotificationType
from .services import (
    AnnouncementError,
    email_preferences_for,
    retry_failed_email,
    send_announcement,
)


@login_required(login_url='login')
def notification_list(request):
    qs = Notification.objects.filter(recipient=request.user)
    type_filter = request.GET.get('type', '').strip().upper()
    read_filter = request.GET.get('is_read', '').strip().lower()
    search = request.GET.get('search', '').strip()
    if type_filter in NotificationType.values:
        qs = qs.filter(notification_type=type_filter)
    if read_filter in ('true', 'false'):
        qs = qs.filter(is_read=read_filter == 'true')
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(message__icontains=search))

    page = Paginator(qs.order_by('-created_at'), 20).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'notifications/list.html', {
        'notifications': page,
        'unread_count': Notification.objects.filter(
            recipient=request.user, is_read=False
        ).count(),
        'type_filter': type_filter,
        'read_filter': read_filter,
        'search': search,
        'type_choices': NotificationType.choices,
        'querystring': params.urlencode(),
    })


@login_required(login_url='login')
def notification_detail(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.mark_as_read()
    return render(request, 'notifications/detail.html', {
        'notification': notification,
    })


@login_required(login_url='login')
@require_POST
def notification_mark_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.mark_as_read()
    messages.success(request, 'Notification marked as read.')
    return redirect(request.POST.get('next') or 'notifications:list')


@login_required(login_url='login')
@require_POST
def notification_mark_all_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications:list')


@login_required(login_url='login')
def email_preferences(request):
    prefs = email_preferences_for(request.user)
    if request.method == 'POST':
        for field in (
            'account_emails', 'academic_emails', 'attendance_emails',
            'fee_emails', 'announcement_emails',
        ):
            setattr(prefs, field, request.POST.get(field) == 'on')
        prefs.save()
        messages.success(request, 'Email preferences updated.')
        return redirect('notifications:preferences')
    return render(request, 'notifications/preferences.html', {'preferences': prefs})


@role_required('principal')
def email_log_list(request):
    qs = EmailLog.objects.select_related('notification', 'notification__recipient')
    status_filter = request.GET.get('status', '').strip().upper()
    type_filter = request.GET.get('type', '').strip().upper()
    search = request.GET.get('search', '').strip()
    if status_filter in EmailLog.Status.values:
        qs = qs.filter(status=status_filter)
    if type_filter in NotificationType.values:
        qs = qs.filter(notification__notification_type=type_filter)
    if search:
        qs = qs.filter(
            Q(subject__icontains=search)
            | Q(recipient_email__icontains=search)
            | Q(notification__recipient__username__icontains=search)
        )
    page = Paginator(qs.order_by('-created_at'), 25).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'notifications/email_logs.html', {
        'email_logs': page,
        'status_filter': status_filter,
        'type_filter': type_filter,
        'search': search,
        'status_choices': EmailLog.Status.choices,
        'type_choices': NotificationType.choices,
        'querystring': params.urlencode(),
    })


@role_required('principal')
def announcement_create(request):
    if request.method == 'POST':
        try:
            result = send_announcement(
                request.user,
                title=request.POST.get('title', ''),
                message=request.POST.get('message', ''),
                roles=request.POST.getlist('roles'),
                send_email=request.POST.get('send_email') == 'on',
            )
        except AnnouncementError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request,
                f'Announcement sent to {result["recipients"]} recipients.',
            )
            return redirect('notifications:email_logs')

    return render(request, 'notifications/announcement_form.html', {
        'role_choices': (
            ('student', 'Students'),
            ('staff', 'Staff / Faculty'),
            ('principal', 'Principals'),
        ),
    })


@role_required('principal')
@require_POST
def email_log_retry(request, pk):
    log = get_object_or_404(EmailLog, pk=pk)
    if log.status == EmailLog.Status.SENT:
        messages.error(request, 'This email has already been sent.')
    elif retry_failed_email(log):
        messages.success(request, f'Retry queued for {log.recipient_email}.')
    else:
        messages.error(request, 'Only failed emails can be retried.')
    return redirect('notifications:email_logs')
