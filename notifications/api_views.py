"""DRF endpoints for notifications, preferences and delivery logs."""

from __future__ import annotations

import logging

from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .api_permissions import IsPrincipal
from .models import EmailLog, EmailPreference, Notification
from .serializers import (
    AnnouncementResultSerializer,
    AnnouncementSerializer,
    EmailLogSerializer,
    EmailPreferenceSerializer,
    NotificationSerializer,
)
from .services import AnnouncementError, email_preferences_for, send_announcement

logger = logging.getLogger(__name__)


class NotificationPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = NotificationPagination

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user)
        params = self.request.query_params
        if params.get('type'):
            qs = qs.filter(notification_type=params['type'].upper())
        if params.get('is_read') in ('true', 'false'):
            qs = qs.filter(is_read=params['is_read'] == 'true')
        search = params.get('search', '').strip()
        if search:
            qs = qs.filter(title__icontains=search) | qs.filter(message__icontains=search)
        ordering = params.get('ordering', '-created_at')
        allowed = {
            'created_at', '-created_at', 'notification_type', '-notification_type',
            'is_read', '-is_read',
        }
        if ordering not in allowed:
            ordering = '-created_at'
        return qs.order_by(ordering).distinct()


class NotificationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        notification = get_object_or_404(
            Notification, pk=pk, recipient=request.user
        )
        return Response(NotificationSerializer(notification).data)


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        notification = get_object_or_404(
            Notification, pk=pk, recipient=request.user
        )
        notification.mark_as_read()
        return Response(NotificationSerializer(notification).data)

    post = patch


class NotificationMarkAllReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(
            recipient=request.user, is_read=False
        ).update(is_read=True)
        return Response({'updated': updated})


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(
            recipient=request.user, is_read=False
        ).count()
        return Response({'unread_count': count, 'count': count})


class EmailPreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        prefs = email_preferences_for(request.user)
        return Response(EmailPreferenceSerializer(prefs).data)

    def patch(self, request):
        prefs = email_preferences_for(request.user)
        serializer = EmailPreferenceSerializer(prefs, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class EmailHistoryView(generics.ListAPIView):
    serializer_class = EmailLogSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = NotificationPagination

    def get_queryset(self):
        qs = EmailLog.objects.filter(
            notification__recipient=self.request.user
        ).select_related('notification')
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param.upper())
        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(subject__icontains=search) | qs.filter(
                recipient_email__icontains=search
            )
        return qs.order_by('-created_at')


class AdminEmailLogListView(generics.ListAPIView):
    serializer_class = EmailLogSerializer
    permission_classes = [IsPrincipal]
    pagination_class = NotificationPagination
    queryset = EmailLog.objects.select_related('notification').order_by('-created_at')

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get('status'):
            qs = qs.filter(status=params['status'].upper())
        if params.get('type'):
            qs = qs.filter(notification__notification_type=params['type'].upper())
        if params.get('recipient'):
            qs = qs.filter(recipient_email__icontains=params['recipient'])
        if params.get('date_from'):
            qs = qs.filter(created_at__date__gte=params['date_from'])
        if params.get('date_to'):
            qs = qs.filter(created_at__date__lte=params['date_to'])
        search = params.get('search', '').strip()
        if search:
            qs = qs.filter(subject__icontains=search) | qs.filter(
                recipient_email__icontains=search
            )
        return qs.order_by('-created_at')


class AdminEmailLogDetailView(APIView):
    permission_classes = [IsPrincipal]

    def get(self, request, pk):
        log = get_object_or_404(EmailLog, pk=pk)
        return Response(EmailLogSerializer(log).data)


class AdminRetryEmailView(APIView):
    permission_classes = [IsPrincipal]

    def post(self, request, pk):
        from .services import retry_failed_email

        log = get_object_or_404(EmailLog, pk=pk)
        if log.status == EmailLog.Status.SENT:
            return Response(
                {'detail': 'This email has already been sent.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        retried = retry_failed_email(log)
        log.refresh_from_db(fields=['status', 'attempts'])
        return Response(
            {'retried': retried, 'status': log.status},
            status=status.HTTP_202_ACCEPTED if retried else status.HTTP_400_BAD_REQUEST,
        )


class AdminSendAnnouncementView(APIView):
    permission_classes = [IsPrincipal]

    def post(self, request):
        serializer = AnnouncementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            result = send_announcement(
                request.user,
                title=data['title'],
                message=data['message'],
                roles=data.get('roles'),
                user_ids=data.get('user_ids'),
                send_email=data.get('send_email', True),
            )
        except AnnouncementError as exc:
            response_status = (
                status.HTTP_429_TOO_MANY_REQUESTS
                if exc.code == 'rate_limited'
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({'detail': str(exc)}, status=response_status)

        return Response(
            AnnouncementResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )
