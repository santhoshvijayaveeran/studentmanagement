"""REST API serializers for notifications."""

from __future__ import annotations

from rest_framework import serializers

from .models import EmailLog, EmailPreference, Notification, NotificationType


class NotificationSerializer(serializers.ModelSerializer):
    notification_type_label = serializers.CharField(
        source='get_notification_type_display', read_only=True
    )

    class Meta:
        model = Notification
        fields = (
            'id', 'title', 'message', 'notification_type',
            'notification_type_label', 'is_read', 'created_at',
        )
        read_only_fields = fields


class EmailLogSerializer(serializers.ModelSerializer):
    """Public-facing email history fields.

    ``context_data`` and ``error_message`` are intentionally excluded because
    they can contain delivery details that should not be exposed via APIs.
    """

    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = EmailLog
        fields = (
            'id', 'recipient_email', 'subject', 'template_name', 'status',
            'status_label', 'attempts', 'created_at', 'sent_at',
        )
        read_only_fields = fields


class EmailPreferenceSerializer(serializers.ModelSerializer):
    security_emails_note = serializers.SerializerMethodField()

    class Meta:
        model = EmailPreference
        fields = (
            'account_emails', 'academic_emails', 'attendance_emails',
            'fee_emails', 'announcement_emails', 'security_emails_note',
            'updated_at',
        )
        read_only_fields = ('security_emails_note', 'updated_at')

    def get_security_emails_note(self, obj) -> str:
        return 'Security emails cannot be disabled.'


class AnnouncementSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    message = serializers.CharField()
    roles = serializers.ListField(
        child=serializers.ChoiceField(
            choices=('student', 'staff', 'principal', 'faculty', 'admin')
        ),
        required=False,
        allow_empty=False,
    )
    user_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )
    send_email = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if not attrs.get('roles') and not attrs.get('user_ids'):
            raise serializers.ValidationError(
                'Provide at least one role or explicit user id.'
            )
        return attrs


class AnnouncementResultSerializer(serializers.Serializer):
    notifications_created = serializers.IntegerField()
    recipients = serializers.IntegerField()
