"""Lightweight health-check endpoint for load balancers and containers."""

from django.db import connection
from django.http import JsonResponse


def healthz(request):
    """Return 200 when the application can reach the database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception as exc:  # pragma: no cover - exercised only on failure
        return JsonResponse({'status': 'error', 'detail': str(exc)}, status=503)
    return JsonResponse({'status': 'ok'})
