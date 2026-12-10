"""
Django signals for automatic notification triggers.

Signals are intentionally thin.  Every notification is created through
``notifications.events`` so that wording, preferences, delivery logging,
deduplication and retries behave consistently.  The legacy
``students.email_service`` module is no longer called from here.
"""

from __future__ import annotations

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

logger = logging.getLogger(__name__)


# Grade and Fee notifications are handled centrally by
# ``notifications.signals`` so that every event flows through the same
# notification service.  Do not register duplicate handlers here.


@receiver(post_save, sender='students.Enrollment')
def notify_enrollment_confirmed(sender, instance, created, **kwargs):
    """Send a notification when an enrollment is created."""
    if not created:
        return
    from notifications import events

    try:
        events.enrollment_confirmed(instance)
    except Exception:
        logger.exception('Error in enrollment notification signal')


@receiver(post_save, sender='students.Transcript')
def check_academic_standing(sender, instance, created, update_fields, **kwargs):
    """Notify students whose academic standing needs attention."""
    if instance.academic_standing not in ('Satisfactory', 'Probation'):
        return
    from notifications import events

    try:
        events.academic_warning(instance)
    except Exception:
        logger.exception('Error in transcript notification signal')


def setup_signals():
    """Register all signals. Call this in apps.py ready() method."""
    pass  # Signals auto-register when this module is imported
