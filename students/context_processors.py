"""Global template context available on every page (used by the shared
nav shell in templates/base.html)."""

from .permissions import is_student, is_staff, is_principal


def nav_context(request):
    """Provide sidebar/header data: unread notification count and recent
    notifications for the logged-in user. Kept cheap (two indexed queries)
    since it runs on every request."""
    unread_notifications = 0
    recent_notifications = []
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        from notifications.models import Notification

        qs = Notification.objects.filter(recipient=user).only(
            'id', 'title', 'notification_type', 'is_read', 'created_at'
        )
        unread_notifications = qs.filter(is_read=False).count()
        recent_notifications = list(qs[:5])
        role_flags = {
            'rbac_is_student': is_student(user),
            'rbac_is_staff': is_staff(user),
            'rbac_is_principal': is_principal(user),
            'rbac_can_manage_students': is_principal(user),
            'rbac_can_manage_academics': is_principal(user) or is_staff(user),
            'rbac_can_delete': is_principal(user),
        }
    else:
        role_flags = {
            'rbac_is_student': False,
            'rbac_is_staff': False,
            'rbac_is_principal': False,
            'rbac_can_manage_students': False,
            'rbac_can_manage_academics': False,
            'rbac_can_delete': False,
        }

    return {
        'nav_unread_notifications': unread_notifications,
        'nav_recent_notifications': recent_notifications,
        **role_flags,
    }
