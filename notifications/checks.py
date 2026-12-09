"""Django system checks for the notification/email configuration.

Registered with ``deploy=True`` so they run as part of
``python manage.py check --deploy`` and do not interrupt normal local
management commands.
"""

from __future__ import annotations

from django.core.checks import Error, Warning, register

from .providers import validate_email_config


@register(deploy=True)
def email_configuration_check(app_configs, **kwargs):
    """Surface production-blocking email misconfiguration during deployment."""
    result = []
    for issue in validate_email_config():
        check_class = Error if issue.level == 'error' else Warning
        result.append(
            check_class(
                issue.message,
                hint=issue.hint or None,
                id=issue.code,
            )
        )
    return result
