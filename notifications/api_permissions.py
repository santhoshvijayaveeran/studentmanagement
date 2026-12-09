"""DRF permission helpers that reuse the project's centralized RBAC rules."""

from rest_framework.permissions import BasePermission

from students.permissions import is_principal


class IsPrincipal(BasePermission):
    message = 'Principal access is required.'

    def has_permission(self, request, view):
        return is_principal(request.user)
