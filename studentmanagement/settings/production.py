"""Production settings.

Usage::

    DJANGO_SETTINGS_MODULE=studentmanagement.settings.production \
        gunicorn studentmanagement.wsgi:application

This module builds on ``base.py`` so middleware, installed apps and email
behaviour stay identical to development while adding production hardening and
failing fast on unsafe configuration.
"""

from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import BASE_DIR  # noqa: F401

DEBUG = False

# ---------------------------------------------------------------------------
# Fail fast on the mistakes that most often leak data or break sessions.
# ---------------------------------------------------------------------------
if SECRET_KEY.startswith('django-insecure-'):
    raise ImproperlyConfigured(
        'SECRET_KEY is the insecure development default. '
        'Set a long random SECRET_KEY before running in production.'
    )

ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='', cast=Csv())
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS must list the production hostnames.')
if '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS must not contain a wildcard in production.')

SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
SESSION_COOKIE_SECURE = config('SESSION_COOKIE_SECURE', default=True, cast=bool)
CSRF_COOKIE_SECURE = config('CSRF_COOKIE_SECURE', default=True, cast=bool)
SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=31536000, cast=int)
SECURE_HSTS_INCLUDE_SUBDOMAINS = config(
    'SECURE_HSTS_INCLUDE_SUBDOMAINS', default=True, cast=bool
)
SECURE_HSTS_PRELOAD = config('SECURE_HSTS_PRELOAD', default=True, cast=bool)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = config('SECURE_REFERRER_POLICY', default='same-origin')
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

# Async delivery and Redis are the production default.
NOTIFICATIONS_ASYNC_EMAIL = config('NOTIFICATIONS_ASYNC_EMAIL', default=True, cast=bool)
WHITENOISE_MAX_AGE = config('WHITENOISE_MAX_AGE', default=86400, cast=int)

CACHES = {
    'default': {
        'BACKEND': config(
            'CACHE_BACKEND',
            default='django.core.cache.backends.locmem.LocMemCache',
        ),
        'LOCATION': config('CACHE_LOCATION', default=''),
    }
}

LOG_LEVEL = config('LOG_LEVEL', default='INFO')
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(parents=True, exist_ok=True)
_LOG_FORMAT = '{levelname} {asctime} {module} {process:d} {thread:d} {message}'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'verbose': {'format': _LOG_FORMAT, 'style': '{'}},
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'verbose'},
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': str(LOG_DIR / 'django.log'),
            'maxBytes': 10 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'verbose',
        },
    },
    'root': {'handlers': ['console', 'file'], 'level': LOG_LEVEL},
    'loggers': {
        name: {'handlers': ['console', 'file'], 'level': LOG_LEVEL, 'propagate': False}
        for name in ('django', 'students', 'notifications', 'erp')
    },
}

SESSION_COOKIE_AGE = config('SESSION_COOKIE_AGE', default=604800, cast=int)
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = config('CSRF_COOKIE_HTTPONLY', default=True, cast=bool)
