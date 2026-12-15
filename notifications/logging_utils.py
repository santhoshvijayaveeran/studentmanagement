"""Redaction-safe logging helpers for email delivery failures.

Email errors must be actionable for operators without leaking credentials
(SMTP passwords, API keys, OTP/token values) into logs or the delivery audit
table.  Every email code path funnels its exceptions through these helpers.
"""

from __future__ import annotations

import logging
import errno
import socket
from smtplib import (
    SMTPAuthenticationError,
    SMTPConnectError,
    SMTPException,
    SMTPRecipientsRefused,
    SMTPSenderRefused,
    SMTPServerDisconnected,
)

# If any of these markers appear the message is treated as credential-bearing
# and replaced with a generic, non-reversible description.
_SENSITIVE_MARKERS = (
    'password',
    'secret',
    'token',
    'credential',
    'api key',
    'api_key',
    'apikey',
    'authorization',
    'bearer',
)

_MAX_ERROR_LENGTH = 2000


def sanitize_error(error: BaseException, *, limit: int = _MAX_ERROR_LENGTH) -> str:
    """Return a log/DB-safe description of an email exception."""
    message = str(error or '').strip() or error.__class__.__name__
    lowered = message.lower()
    if any(marker in lowered for marker in _SENSITIVE_MARKERS):
        return f'{error.__class__.__name__}: delivery failed (details redacted)'
    return f'{error.__class__.__name__}: {message}'[:limit]


def classify_error(error: BaseException) -> str:
    """Categorise a delivery failure for logs and metrics."""
    if isinstance(error, SMTPAuthenticationError):
        return 'smtp_authentication'
    if isinstance(error, (SMTPConnectError, SMTPServerDisconnected)):
        return 'smtp_connection'
    if isinstance(error, (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError)):
        return 'smtp_connection'
    if isinstance(error, OSError) and error.errno in {
        errno.ECONNREFUSED, errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNRESET,
    }:
        return 'smtp_connection'
    if isinstance(error, OSError) and error.errno == errno.ETIMEDOUT:
        return 'smtp_timeout'
    if isinstance(error, (ConnectionError, socket.timeout, TimeoutError)):
        return 'smtp_timeout'
    if isinstance(error, (SMTPRecipientsRefused, SMTPSenderRefused)):
        return 'smtp_recipient'
    if isinstance(error, SMTPException):
        return 'smtp_error'
    return 'delivery_error'


def log_email_failure(
    logger: logging.Logger,
    error: BaseException,
    *,
    recipient: str | None = None,
    email_log_id: object | None = None,
    stage: str = 'delivery',
) -> None:
    """Log one email failure with its category and a redacted message."""
    logger.error(
        'Email %s failed [%s] for %s (log=%s): %s',
        stage,
        classify_error(error),
        recipient or 'unknown recipient',
        email_log_id or '-',
        sanitize_error(error),
    )
