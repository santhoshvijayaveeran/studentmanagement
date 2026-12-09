from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .permissions import has_role, is_principal


def role_required(*roles, login_url='login'):
    """Require one of the centralized application roles."""
    def decorator(view_func):
        @login_required(login_url=login_url)
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator


def principal_only(view_func):
    return role_required('principal')(view_func)


def staff_only(view_func):
    return role_required('staff')(view_func)


def student_only(view_func):
    return role_required('student')(view_func)


def principal_or_staff(view_func):
    return role_required('principal', 'staff')(view_func)


def http_method_required(*methods):
    """Return 405 for unsupported methods before view code executes."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                from django.http import HttpResponseNotAllowed
                return HttpResponseNotAllowed(list(methods))
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator
