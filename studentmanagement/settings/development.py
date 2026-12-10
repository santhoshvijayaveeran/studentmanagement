"""Local development settings."""

from decouple import config

from .base import *  # noqa: F401,F403

DEBUG = True

ALLOWED_HOSTS = ['*'] if config('ALLOWED_HOSTS', default='*') == '*' else config(
    'ALLOWED_HOSTS', default='*'
).split(',')
# The Django test client connects as ``testserver``; allow it in development so
# smoke scripts work without overriding settings.
if '*' not in ALLOWED_HOSTS and 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, 'testserver']

# Development keeps inline email delivery and the console backend so no SMTP
# credentials or Redis worker are required.
NOTIFICATIONS_ASYNC_EMAIL = False
CELERY_TASK_ALWAYS_EAGER = config('CELERY_TASK_ALWAYS_EAGER', default=True, cast=bool)
