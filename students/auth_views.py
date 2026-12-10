"""Authentication views for password reset and change.

Django's built-in views provide the secure token handling.  These subclasses
add two project-specific behaviours:

* a lightweight per-client rate limit on reset emails, and
* a security notification after a password is actually changed.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.urls import reverse_lazy
from django.utils import timezone

logger = logging.getLogger(__name__)

RESET_RATE_LIMIT = 5
RESET_RATE_WINDOW = 3600

FIELD_CLASS = (
    'w-full px-3 py-2.5 rounded-lg border border-outline-variant/60 '
    'bg-surface-container-lowest text-on-surface font-body-sm text-body-sm '
    'placeholder:text-outline focus:outline-none focus:border-primary '
    'focus:ring-4 focus:ring-primary/15 transition-all'
)


def _apply_field_classes(form):
    for field in form.fields.values():
        field.widget.attrs.update({'class': FIELD_CLASS})
    return form


class StyledPasswordResetForm(auth_forms.PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_field_classes(self)


class StyledSetPasswordForm(auth_forms.SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_field_classes(self)


class StyledPasswordChangeForm(auth_forms.PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_field_classes(self)


def _client_key(request) -> str:
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    address = forwarded.split(',')[0].strip() if forwarded else ''
    return address or request.META.get('REMOTE_ADDR', 'unknown')


def _reset_email_context() -> dict:
    base = getattr(settings, 'FRONTEND_BASE_URL', '').rstrip('/')
    return {
        'institution_name': getattr(settings, 'INSTITUTION_NAME', 'SANZA Univercity'),
        'support_email': getattr(settings, 'SUPPORT_EMAIL', settings.DEFAULT_FROM_EMAIL),
        'current_year': timezone.now().year,
        'site_unsubscribe_url': f'{base}/notifications/preferences/',
    }


class RateLimitedPasswordResetView(auth_views.PasswordResetView):
    form_class = StyledPasswordResetForm
    template_name = 'registration/password_reset_form.html'
    email_template_name = 'registration/password_reset_email.txt'
    html_email_template_name = 'registration/password_reset_email.html'
    subject_template_name = 'registration/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['institution_name'] = getattr(
            settings, 'INSTITUTION_NAME', 'SANZA Univercity'
        )
        return context

    def form_valid(self, form):
        key = f'password-reset:{_client_key(self.request)}'
        cache.add(key, 0, timeout=RESET_RATE_WINDOW)
        try:
            attempts = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=RESET_RATE_WINDOW)
            attempts = 1
        if attempts > RESET_RATE_LIMIT:
            form.add_error(
                None,
                'Too many password reset requests from this device. '
                'Please try again later.',
            )
            return self.form_invalid(form)
        self.extra_email_context = _reset_email_context()
        return super().form_valid(form)


class NotifyingPasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    form_class = StyledSetPasswordForm
    template_name = 'registration/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

    def form_valid(self, form):
        response = super().form_valid(form)
        user = getattr(form, 'user', None)
        if user is not None:
            try:
                from notifications.events import password_changed

                password_changed(user)
            except Exception:
                logger.exception('Could not send password-reset security notice')
        return response


class NotifyingPasswordChangeView(auth_views.PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = 'registration/password_change_form.html'
    success_url = reverse_lazy('password_change_done')

    def form_valid(self, form):
        response = super().form_valid(form)
        try:
            from notifications.events import password_changed

            password_changed(self.request.user)
        except Exception:
            logger.exception('Could not send password-change security notice')
        return response


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'registration/password_reset_done.html'


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'registration/password_reset_complete.html'


class PasswordChangeDoneView(auth_views.PasswordChangeDoneView):
    template_name = 'registration/password_change_done.html'
