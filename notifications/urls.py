from django.urls import path

from . import views

app_name = 'notifications'

urlpatterns = [
    path('', views.notification_list, name='list'),
    path('preferences/', views.email_preferences, name='preferences'),
    path('mark-all-read/', views.notification_mark_all_read, name='mark_all_read'),
    path('admin/email-logs/', views.email_log_list, name='email_logs'),
    path('admin/email-logs/<uuid:pk>/retry/', views.email_log_retry, name='email_log_retry'),
    path('admin/send-announcement/', views.announcement_create, name='announcement_create'),
    path('<int:pk>/', views.notification_detail, name='detail'),
    path('<int:pk>/read/', views.notification_mark_read, name='mark_read'),
]
