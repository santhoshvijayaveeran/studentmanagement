"""Centralized role and object-permission helpers for the traditional Django UI."""

from django.core.exceptions import PermissionDenied

STUDENT = 'student'
STAFF = 'staff'
PRINCIPAL = 'principal'

LEGACY_STAFF_ROLES = {'staff', 'faculty'}
LEGACY_PRINCIPAL_ROLES = {'principal', 'admin'}


def is_student(user):
    return bool(user and user.is_authenticated and user.role == STUDENT)


def is_staff(user):
    return bool(user and user.is_authenticated and (user.role in LEGACY_STAFF_ROLES or user.is_staff))


def is_principal(user):
    return bool(user and user.is_authenticated and (user.role in LEGACY_PRINCIPAL_ROLES or user.is_superuser))


def has_role(user, *roles):
    if not user or not user.is_authenticated:
        return False
    return any({
        STUDENT: is_student(user),
        STAFF: is_staff(user),
        PRINCIPAL: is_principal(user),
    }.get(role, False) for role in roles)


def can_view_student(user, student):
    if is_principal(user):
        return True
    if is_student(user):
        return getattr(student, 'user_id', None) == getattr(user, 'id', None)
    if is_staff(user):
        try:
            faculty = user.faculty_profile
        except Exception:
            return False
        return student.enrollments.filter(course__instructor=faculty).exists()
    return False


def can_manage_course(user, course):
    if is_principal(user):
        return True
    if is_staff(user):
        try:
            return course.instructor_id == user.faculty_profile.id
        except Exception:
            return False
    return False


def require_role(user, *roles):
    if not has_role(user, *roles):
        raise PermissionDenied("You do not have permission to access this page.")
