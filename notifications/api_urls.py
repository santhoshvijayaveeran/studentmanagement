from django.urls import path

from . import api_views

urlpatterns = [
    path('', api_views.NotificationListView.as_view(), name='notification_api_list'),
    path('unread-count/', api_views.NotificationUnreadCountView.as_view(), name='notification_api_unread_count'),
    path('mark-all-read/', api_views.NotificationMarkAllReadView.as_view(), name='notification_api_mark_all_read'),
    path('preferences/', api_views.EmailPreferenceView.as_view(), name='notification_api_preferences'),
    path('email-history/', api_views.EmailHistoryView.as_view(), name='notification_api_email_history'),
    path('admin/email-logs/', api_views.AdminEmailLogListView.as_view(), name='notification_api_admin_logs'),
    path('admin/email-logs/<uuid:pk>/', api_views.AdminEmailLogDetailView.as_view(), name='notification_api_admin_log_detail'),
    path('admin/retry/<uuid:pk>/', api_views.AdminRetryEmailView.as_view(), name='notification_api_admin_retry'),
    path('admin/send-announcement/', api_views.AdminSendAnnouncementView.as_view(), name='notification_api_send_announcement'),
    path('<int:pk>/', api_views.NotificationDetailView.as_view(), name='notification_api_detail'),
    path('<int:pk>/read/', api_views.NotificationMarkReadView.as_view(), name='notification_api_mark_read'),
]
