"""Production settings for the Student Management System.

Usage::

    DJANGO_SETTINGS_MODULE=studentmanagement.settings_prod \
        gunicorn studentmanagement.wsgi:application

This module intentionally builds on ``settings.py`` instead of redefining the
project from scratch. That keeps middleware, installed apps and email settings
identical to development while adding production-only hardening.
"""

from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR  # noqa: F401

DEBUG = config('DEBUG', default=False, cast=bool)

# ---------------------------------------------------------------------------
# Fail fast on the mistakes that most often leak data or break sessions.
# ---------------------------------------------------------------------------
if not DEBUG:
    if SECRET_KEY.startswith('django-insecure-'):
        raise ImproperlyConfigured(
            'SECRET_KEY is the insecure development default. '
            'Set a long random SECRET_KEY before running in production.'
        )

    ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='', cast=Csv())
    if not ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            'ALLOWED_HOSTS must list the production hostnames.'
        )
    if '*' in ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            'ALLOWED_HOSTS must not contain a wildcard in production.'
        )

    SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
    SESSION_COOKIE_SECURE = config('SESSION_COOKIE_SECURE', default=True, cast=bool)
    CSRF_COOKIE_SECURE = config('CSRF_COOKIE_SECURE', default=True, cast=bool)
    SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=31536000, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = config(
        'SECURE_HSTS_INCLUDE_SUBDOMAINS', default=True, cast=bool
    )
    SECURE_HSTS_PRELOAD = config('SECURE_HSTS_PRELOAD', default=True, cast=bool)
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = config(
        'SECURE_REFERRER_POLICY', default='same-origin'
    )
    SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
    X_FRAME_OPTIONS = 'DENY'

# The console backend must never be the production default. If the operator
# explicitly leaves it in place, ``check --deploy`` and ``check_email_config``
# report a blocking error.
if not DEBUG and EMAIL_BACKEND.endswith('console.EmailBackend'):
    EMAIL_BACKEND = config(
        'EMAIL_BACKEND',
        default='django.core.mail.backends.smtp.EmailBackend',
    )

# ---------------------------------------------------------------------------
# Async delivery is the production default. Local development keeps inline
# delivery so Redis is not required.
# ---------------------------------------------------------------------------
NOTIFICATIONS_ASYNC_EMAIL = config(
    'NOTIFICATIONS_ASYNC_EMAIL', default=not DEBUG, cast=bool
)

# ---------------------------------------------------------------------------
# Static files / cache / logging
# ---------------------------------------------------------------------------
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

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': str(LOG_DIR / 'django.log'),
            'maxBytes': 10 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': LOG_LEVEL,
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
        'students': {
            'handlers': ['console', 'file'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
        'notifications': {
            'handlers': ['console', 'file'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
    },
}

SESSION_COOKIE_AGE = config('SESSION_COOKIE_AGE', default=604800, cast=int)
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = config('CSRF_COOKIE_HTTPONLY', default=True, cast=bool)
