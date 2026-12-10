"""Celery application for background email delivery."""

import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'studentmanagement.settings.development')

app = Celery('studentmanagement')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
