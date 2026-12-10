"""Optional event hooks for models owned by the students app.

Signals are intentionally thin: all wording, deduplication and delivery is
delegated to ``notifications.events`` / ``notifications.services``.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from . import events

logger = logging.getLogger(__name__)


@receiver(pre_save, sender='students.LeaveRequest')
def remember_leave_status(sender, instance, **kwargs):
    if not instance.pk:
        instance._previous_status = None
        return
    try:
        instance._previous_status = sender.objects.only('status').get(pk=instance.pk).status
    except sender.DoesNotExist:
        instance._previous_status = None


@receiver(post_save, sender='students.LeaveRequest')
def leave_status_changed(sender, instance, created, **kwargs):
    previous = getattr(instance, '_previous_status', None)
    if previous == instance.status:
        return
    if instance.status in ('approved', 'rejected'):
        try:
            events.leave_status(instance)
        except Exception:
            logger.exception('Could not send leave status notification')


@receiver(post_save, sender='students.Grade')
def grade_released(sender, instance, created, **kwargs):
    if not instance.released:
        return
    try:
        events.grade_released(instance)
    except Exception:
        logger.exception('Could not send grade notification')


@receiver(post_save, sender='students.Fee')
def fee_status_changed(sender, instance, created, **kwargs):
    try:
        if instance.payment_status == 'paid':
            events.fee_paid(instance)
            return
        if instance.payment_status != 'paid':
            days = (instance.due_date - timezone.localdate()).days
            if days <= 7:
                events.fee_reminder(instance, days)
    except Exception:
        logger.exception('Could not send fee notification')


@receiver(post_save, sender='students.Exam')
def exam_created(sender, instance, created, **kwargs):
    if not created:
        return
    try:
        events.exam_published(instance)
    except Exception:
        logger.exception('Could not send exam schedule notification')
