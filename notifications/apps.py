from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'notifications'
    verbose_name = 'Email Notifications'

    def ready(self):
        import notifications.checks  # noqa: F401
        import notifications.signals  # noqa: F401
