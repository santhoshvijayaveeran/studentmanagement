"""Django admin integration for notification auditing and recovery."""

from __future__ import annotations

from django.contrib import admin

from .models import EmailLog, EmailPreference, Notification
from .services import retry_failed_email


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'recipient', 'notification_type', 'is_read', 'created_at',
    )
    list_filter = ('notification_type', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'recipient__username', 'recipient__email')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'deduplication_key')
    autocomplete_fields = ()


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = (
        'subject', 'recipient_email', 'status', 'attempts', 'created_at', 'sent_at',
    )
    list_filter = ('status', 'created_at', 'notification__notification_type')
    search_fields = ('subject', 'recipient_email', 'notification__recipient__username')
    date_hierarchy = 'created_at'
    readonly_fields = (
        'id', 'notification', 'recipient_email', 'subject', 'template_name',
        'status', 'attempts', 'error_message', 'provider_message_id',
        'created_at', 'updated_at', 'sent_at',
    )
    actions = ('retry_selected_failed',)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description='Retry selected failed emails')
    def retry_selected_failed(self, request, queryset):
        retried = 0
        for log in queryset.filter(status=EmailLog.Status.FAILED):
            if retry_failed_email(log):
                retried += 1
        self.message_user(request, f'Queued {retried} failed email(s) for retry.')


@admin.register(EmailPreference)
class EmailPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'account_emails', 'academic_emails', 'attendance_emails',
        'fee_emails', 'announcement_emails', 'updated_at',
    )
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('updated_at',)
