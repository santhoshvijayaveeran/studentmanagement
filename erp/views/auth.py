"""Console authentication and landing page."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from erp import services
from erp.views.common import render_page


@require_http_methods(['GET', 'POST'])
def erp_login(request):
    if request.user.is_authenticated:
        return redirect('erp_dashboard')
    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        user = authenticate(request, username=username, password=password)
        if user is None:
            messages.error(request, 'Invalid username or password.')
        elif user.approval_status == 'pending':
            messages.error(request, 'Your account is awaiting approval.')
        elif user.approval_status == 'rejected' or not user.is_active:
            messages.error(request, 'This account has been disabled.')
        else:
            login(request, user)
            services.record_activity(
                actor=user, module='auth', action='login',
                description=f"{user.get_full_name() or user.username} signed in.",
                target_type='User', target_id=user.pk,
            )
            next_url = request.GET.get('next') or request.POST.get('next')
            return redirect(next_url or 'erp_dashboard')
    return render(request, 'erp/login.html', {'next': request.GET.get('next', '')})


@require_http_methods(['GET', 'POST'])
def erp_logout(request):
    logout(request)
    messages.success(request, 'You have been signed out.')
    return redirect('erp_login')


def index(request):
    if not request.user.is_authenticated:
        return redirect('erp_login')
    return redirect('erp_dashboard')
