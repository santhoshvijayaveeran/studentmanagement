"""Role-based access control for the Nexus ERP (native Django).

The permission matrix drives both the console navigation (templates only render
links the user may use) and server-side view guards (:func:`module_required`).
Query-set scoping helpers enforce object-level security so a hidden link is
never the only defence.
"""

from __future__ import annotations

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from students.models import Student

# ---------------------------------------------------------------------------
# Role definitions
# ---------------------------------------------------------------------------
ADMIN_ROLES = {'admin', 'principal', 'registrar'}
FACULTY_ROLES = {'faculty', 'staff'}
FINANCE_ROLES = {'accountant'}
LIBRARY_ROLES = {'librarian'}
STUDENT_ROLES = {'student'}
PARENT_ROLES = {'parent'}

ALL_ACTIONS = {'view', 'create', 'update', 'delete', 'approve', 'export'}

# module -> role -> allowed actions.  ``admin`` is implicit for every module.
ROLE_PERMISSIONS = {
    'dashboard': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'export'},
        'student': {'view'},
        'parent': {'view'},
        'accountant': {'view', 'export'},
        'librarian': {'view'},
    },
    'students': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'export'},
        'accountant': {'view', 'export'},
        'librarian': {'view'},
        'student': {'view'},
        'parent': {'view'},
    },
    'faculty_members': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
    },
    'courses': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'export'},
        'student': {'view'},
    },
    'departments': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
        'student': {'view'},
    },
    'admissions': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
    },
    'fees': {
        'admin': ALL_ACTIONS,
        'accountant': ALL_ACTIONS,
        'student': {'view', 'export'},
        'parent': {'view'},
    },
    'grades': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'create', 'update', 'approve', 'export'},
        'student': {'view', 'export'},
        'parent': {'view'},
    },
    'exams': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'create', 'update'},
        'student': {'view'},
    },
    'attendance': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'create', 'update', 'export'},
        'student': {'view'},
        'parent': {'view'},
    },
    'timetable': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
        'student': {'view'},
    },
    'assignments': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'create', 'update', 'delete'},
        'student': {'view'},
    },
    'announcements': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'create'},
        'student': {'view'},
        'parent': {'view'},
    },
    'library': {
        'admin': ALL_ACTIONS,
        'librarian': ALL_ACTIONS,
        'faculty': {'view'},
        'student': {'view', 'create'},
    },
    'reports': {
        'admin': ALL_ACTIONS,
        'faculty': {'view', 'export'},
        'accountant': {'view', 'export'},
    },
    'staff': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
    },
    'notifications': {
        'admin': ALL_ACTIONS,
        'faculty': {'view'},
        'student': {'view'},
        'parent': {'view'},
    },
}


def normalize_role(user) -> str:
    """Return a canonical role name for a user."""
    if not user or not getattr(user, 'is_authenticated', False):
        return 'anonymous'
    if getattr(user, 'is_superuser', False):
        return 'admin'
    role = getattr(user, 'role', '') or ''
    if role in ADMIN_ROLES:
        return 'admin'
    return role


def actions_for_role(role: str, module: str) -> set:
    if role == 'admin':
        return set(ALL_ACTIONS)
    return set(ROLE_PERMISSIONS.get(module, {}).get(role, set()))


def has_module_permission(user, module: str, action: str = 'view') -> bool:
    role = normalize_role(user)
    if role == 'anonymous':
        return False
    return action in actions_for_role(role, module)


def permission_matrix(user) -> dict:
    """Return ``{module: [actions]}`` for the given user."""
    role = normalize_role(user)
    return {module: sorted(actions_for_role(role, module)) for module in ROLE_PERMISSIONS}


# ---------------------------------------------------------------------------
# View guards
# ---------------------------------------------------------------------------
def module_required(module: str, action: str = 'view'):
    """Guard a view with the module/action matrix.

    Anonymous users are redirected to the console login; authenticated users
    without the permission receive a 403.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), '/erp/login/')
            if not has_module_permission(request.user, module, action):
                raise PermissionDenied('You do not have permission to perform this action.')
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def role_required(*roles):
    """Guard a view by canonical role name."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), '/erp/login/')
            if normalize_role(request.user) not in set(roles):
                raise PermissionDenied('You do not have permission to view this page.')
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


# ---------------------------------------------------------------------------
# Query-set scoping helpers (object level security)
# ---------------------------------------------------------------------------
def scope_students(queryset, user):
    role = normalize_role(user)
    if role in ('admin', 'accountant', 'librarian'):
        return queryset
    if role == 'faculty':
        faculty = getattr(user, 'faculty_profile', None)
        if not faculty:
            return queryset.none()
        return queryset.filter(enrollments__course__instructor=faculty).distinct()
    if role == 'student':
        return queryset.filter(user=user)
    if role == 'parent':
        parent = getattr(user, 'parent_profile', None)
        if not parent:
            return queryset.none()
        return queryset.filter(parent_guardians=parent)
    return queryset.none()


def scope_courses(queryset, user):
    role = normalize_role(user)
    if role in ('admin', 'faculty', 'librarian'):
        return queryset
    if role == 'student':
        student = getattr(user, 'student_profile', None)
        if not student:
            return queryset.none()
        return queryset.filter(enrollments__student=student).distinct()
    return queryset.none()


def scope_grades(queryset, user):
    role = normalize_role(user)
    if role == 'admin':
        return queryset
    if role == 'faculty':
        faculty = getattr(user, 'faculty_profile', None)
        return queryset.filter(enrollment__course__instructor=faculty) if faculty else queryset.none()
    if role == 'student':
        student = getattr(user, 'student_profile', None)
        return queryset.filter(enrollment__student=student) if student else queryset.none()
    if role == 'parent':
        parent = getattr(user, 'parent_profile', None)
        return queryset.filter(enrollment__student__in=parent.students.all()) if parent else queryset.none()
    return queryset.none()


def scope_fees(queryset, user):
    role = normalize_role(user)
    if role in ('admin', 'accountant'):
        return queryset
    if role == 'student':
        student = getattr(user, 'student_profile', None)
        return queryset.filter(student=student) if student else queryset.none()
    if role == 'parent':
        parent = getattr(user, 'parent_profile', None)
        return queryset.filter(student__in=parent.students.all()) if parent else queryset.none()
    return queryset.none()


def scope_payments(queryset, user):
    role = normalize_role(user)
    if role in ('admin', 'accountant'):
        return queryset
    if role == 'student':
        student = getattr(user, 'student_profile', None)
        return queryset.filter(fee__student=student) if student else queryset.none()
    if role == 'parent':
        parent = getattr(user, 'parent_profile', None)
        return queryset.filter(fee__student__in=parent.students.all()) if parent else queryset.none()
    return queryset.none()
