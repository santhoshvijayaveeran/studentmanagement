# Email Notification System

A production-oriented notification subsystem for the Student Management System.
It provides in-app notifications, HTML email delivery, per-user preferences,
delivery audit logs, Celery retries, REST APIs and role-based administration.

The implementation lives in the `notifications` Django app and integrates with
the existing custom user model (`students.User`) and centralized RBAC helpers.

---

## 1. Architecture

```text
User action / business event
        │
        ▼
notifications.services  (validation, preferences, notification + EmailLog)
        │
        ▼
transaction.on_commit() / inline dev dispatch
        │
        ▼
notifications.tasks.send_notification_email  (Celery worker)
        │
        ▼
Django EmailMultiAlternatives → SMTP provider → recipient
```

Delivery state is stored in the database. Celery tasks are idempotent and use
database row locks so a retried or duplicated task cannot send the same email
twice. The in-app `Notification` record is always created before email delivery
is attempted.

### Key files

| Path | Purpose |
|---|---|
| `notifications/models.py` | `Notification`, `EmailLog`, `EmailPreference` |
| `notifications/services.py` | Centralized notification/email service |
| `notifications/tasks.py` | Celery delivery and retry tasks |
| `notifications/events.py` | Reusable business-event helpers |
| `notifications/signals.py` | Thin hooks for leave, grade, fee and exam events |
| `notifications/api_views.py` | DRF endpoints |
| `notifications/views.py` | Server-rendered notification center |
| `notifications/templates/notifications/emails/` | Responsive HTML emails |
| `notifications/admin.py` | Django admin audit and retry actions |

---

## 2. Installation

```bash
cd /home/santhoshkumar/my_projects/studentmanagement
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example studentmanagement/.env   # edit values
python manage.py migrate
python manage.py check
```

The new dependencies are:

```text
celery==5.7.0
redis==5.3.1
```

Local development works without Redis because email dispatch defaults to
synchronous execution. Set `NOTIFICATIONS_ASYNC_EMAIL=True` in production.

---

## 3. Environment variables

| Variable | Default | Notes |
|---|---|---|
| `SECRET_KEY` | dev key | Required in production |
| `DEBUG` | `True` | Set `False` in production |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | SQLite fallback | PostgreSQL recommended |
| `EMAIL_BACKEND` | console | Use `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | `smtp.gmail.com` | Provider SMTP host |
| `EMAIL_PORT` | `587` | TLS port |
| `EMAIL_USE_TLS` | `True` | Keep enabled for port 587 |
| `EMAIL_HOST_USER` | empty | SMTP login |
| `EMAIL_HOST_PASSWORD` | empty | SMTP app password/API key |
| `DEFAULT_FROM_EMAIL` | `noreply@example.com` | Must be a verified sender |
| `SUPPORT_EMAIL` | `DEFAULT_FROM_EMAIL` | Shown in email footer |
| `FRONTEND_BASE_URL` | `http://localhost:8000` | Used in CTA links |
| `INSTITUTION_NAME` | `SANZA UNIVERSITY` | Email branding |
| `NOTIFICATIONS_ASYNC_EMAIL` | `False` | `True` routes via Celery |
| `NOTIFICATIONS_MAX_EMAIL_ATTEMPTS` | `5` | Bounded retry limit |
| `NOTIFICATIONS_MAX_BULK_RECIPIENTS` | `500` | Bulk recipient safety cap |
| `NOTIFICATIONS_ANNOUNCEMENT_RATE_LIMIT` | `20` | Announcements per window |
| `NOTIFICATIONS_ANNOUNCEMENT_RATE_WINDOW` | `3600` | Rate-limit window in seconds |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis broker |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/1` | Redis result backend |
| `CELERY_TASK_ALWAYS_EAGER` | `False` | Local debugging only |

Never commit real SMTP credentials. The repository’s existing `.env` files are
ignored by `.gitignore`.

---

## 4. SMTP provider setup

### Gmail (development/testing)

1. Enable 2-Step Verification on the Google account.
2. Create an App Password (Google Account → Security → App passwords).
3. Configure:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-account@gmail.com
EMAIL_HOST_PASSWORD=the-16-character-app-password
DEFAULT_FROM_EMAIL=SANZA UNIVERSITY <your-account@gmail.com>
```

Gmail has daily sending limits; do not use it for large production volumes.

### Brevo

```dotenv
EMAIL_HOST=smtp-relay.brevo.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-brevo-smtp-login
EMAIL_HOST_PASSWORD=your-brevo-smtp-key
DEFAULT_FROM_EMAIL=SANZA UNIVERSITY <no-reply@your-verified-domain.edu>
```

### SendGrid

```dotenv
EMAIL_HOST=smtp.sendgrid.net
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=apikey
EMAIL_HOST_PASSWORD=your-sendgrid-api-key
DEFAULT_FROM_EMAIL=SANZA UNIVERSITY <no-reply@your-verified-domain.edu>
```

### Production sender authentication

Use a dedicated verified domain and configure:

- **SPF** — authorize the provider’s sending IPs in DNS.
- **DKIM** — publish the provider’s DKIM keys.
- **DMARC** — start with `p=none`, monitor, then move to `p=quarantine` or
  `p=reject`.
- Use a stable `DEFAULT_FROM_EMAIL`; avoid free-mail “from” addresses.

---

## 5. Redis and Celery

Start Redis (example):

```bash
redis-server
# or
docker run -d --name notifications-redis -p 6379:6379 redis:7-alpine
```

Start the worker from the project root:

```bash
celery -A studentmanagement worker -l info
```

For higher throughput use concurrency and queues:

```bash
celery -A studentmanagement worker -l info -Q celery -c 4
```

Celery automatically discovers `notifications.tasks`. Delivery settings:

- bounded retries (default 5);
- exponential backoff with a 1-hour ceiling;
- permanent SMTP errors are not retried endlessly;
- `acks_late=True` and database locking protect against duplicate sends;
- task results are ignored so recipient data is not stored in Celery results.

When `NOTIFICATIONS_ASYNC_EMAIL=False` the same task is executed inline with
`apply()`; this keeps development and the test suite independent of Redis.

### Health check

Run `python manage.py check` and verify both services:

```bash
redis-cli ping
celery -A studentmanagement inspect ping
```

Celery Beat is not required for the core flows. If scheduled fee reminders or
digests are added later, configure them in `CELERY_BEAT_SCHEDULE` and run:

```bash
celery -A studentmanagement beat -l info
```

---

## 6. Database models

### Notification

`recipient`, `title`, `message`, `notification_type`, `is_read`, `created_at`,
plus an optional `deduplication_key` used to make retried business events
idempotent.

Types: `ACCOUNT`, `ATTENDANCE`, `ASSIGNMENT`, `EXAM`, `FEE`, `LEAVE`,
`ANNOUNCEMENT`, `SECURITY`.

### EmailLog

UUID primary key, linked notification, recipient email, subject, template,
sanitized context, status (`PENDING`, `PROCESSING`, `SENT`, `FAILED`), attempts,
error message, provider message id and timestamps. Indexed by status, recipient
and notification.

### EmailPreference

One row per user with account, academic, attendance, fee and announcement
switches. `SECURITY` emails always bypass preferences.

The legacy `students.Notification` model is retained for backwards
compatibility with older code paths and tests. New notification-center activity
uses `notifications.Notification`.

---

## 7. Service API

All business code should call `notifications.services`:

```python
from notifications.models import NotificationType
from notifications.services import notify_user, notify_users, send_notification

notify_user(
    user,
    'Fee payment confirmed',
    'We received your payment.',
    NotificationType.FEE,
    deduplication_key=f'fee-paid:{fee.pk}',
    template_name='notifications/emails/student_notification.html',
)
```

Functions:

- `create_notification(recipient, title, message, notification_type, deduplication_key='')`
- `queue_email(notification, template_name='', context=None)`
- `send_html_email(email_log)`
- `send_notification(recipient, title, message, notification_type, ...)`
- `notify_user(user, title, message, notification_type, ...)`
- `notify_users(users, title, message, notification_type, ...)`
- `retry_failed_email(email_log_or_id)`
- `email_preferences_for(user)`

The service validates email addresses, checks preferences, refuses inactive
users, creates both records, and dispatches the task after commit.

---

## 8. Implemented business events

| Event | Recipient | Type |
|---|---|---|
| Registration welcome | New user | `ACCOUNT` |
| New registration alert | Principals | `ACCOUNT` |
| Account approved/rejected | User | `ACCOUNT` |
| Attendance absence alert | Student | `ATTENDANCE` |
| Low attendance warning (helper for periodic checks) | Student + principal | `ATTENDANCE` |
| Grade/result publication | Student | `EXAM` |
| Fee reminder (within 7 days) | Student | `FEE` |
| Fee payment confirmation | Student | `FEE` |
| Exam schedule published | Enrolled students | `EXAM` |
| Leave approved/rejected | Requesting user | `LEAVE` |
| Password changed / security alert | Affected user | `SECURITY` |
| Principal announcement | Selected roles/users | `ANNOUNCEMENT` |

`notifications.events.password_changed(user)` and
`notifications.events.security_alert(user, title, message)` are available for
any future authentication/security workflow; security mail always bypasses the
user's email preferences.

The repository does not currently contain assignment, complaint or timetable
publication models with a stable business workflow, so those events are
documented as dependencies rather than invented relationships. The
`ASSIGNMENT` notification type maps to the reusable
`notifications/emails/student_notification.html` design and is ready to use
once an assignment model/event is added.

### Sanza University email designs

Every outgoing email uses one of five table-based, inline-CSS designs from the
Sanza University email system:

| Design | Template | Typical use |
|---|---|---|
| Admission offer | `notifications/emails/admission_offer.html` | Admission offers and enrolment instructions |
| Student notification | `notifications/emails/student_notification.html` | Account, attendance, assignment, fee, leave, security and student announcements |
| Examination and results | `notifications/emails/examination_results.html` | Exam schedules, result publication and academic standing |
| Faculty communication | `notifications/emails/faculty_communication.html` | Faculty/staff official communications |
| Administration circular | `notifications/emails/administration_circular.html` | Principal announcements and institutional circulars |

Shared branding, header, footer, CTA and detail-row partials live under
`notifications/templates/notifications/emails/partials/`. The bundled emblem is
served from `notifications/static/notifications/img/sanza-university-emblem.png`;
set `EMAIL_LOGO_URL` to an absolute CDN URL when the static host is not reachable
from email clients.

---

## 9. HTML views

The notification centre is server rendered; there is no JSON API. All routes
require an authenticated session.

### User routes

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/notifications/` | Own notifications (pagination, `type`, `is_read`, `search`) |
| `GET` | `/notifications/<id>/` | Own notification detail (marks it read) |
| `POST` | `/notifications/<id>/read/` | Mark one as read |
| `POST` | `/notifications/mark-all-read/` | Mark all as read |
| `GET` / `POST` | `/notifications/preferences/` | Email preference settings |

### Principal routes

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/notifications/admin/email-logs/` | All delivery logs |
| `POST` | `/notifications/admin/email-logs/<uuid>/retry/` | Retry a failed email |
| `GET` / `POST` | `/notifications/admin/send-announcement/` | Send an announcement |

Announcement form fields: `title`, `message`, `roles` (repeated), and an
optional `send_email` checkbox.


---

## 10. RBAC matrix

| Capability | Student | Staff | Principal |
|---|---|---|---|
| View own notifications | ✅ | ✅ | ✅ |
| Mark own notifications read | ✅ | ✅ | ✅ |
| Update own preferences | ✅ | ✅ | ✅ |
| View own email history | ✅ | ✅ | ✅ |
| View another user's notifications | ❌ | ❌ | ❌ |
| View system-wide email logs | ❌ | ❌ | ✅ |
| Retry failed email | ❌ | ❌ | ✅ |
| Send administrative announcement | ❌ | ❌ | ✅ |

Object-level checks use `recipient=request.user` and `students.permissions`
helpers; frontend visibility is never treated as authorization.

---

## 11. Frontend integration

- `/notifications/` — notification center with search/type/read filters.
- `/notifications/<id>/` — detail view; opening marks it read.
- `/notifications/preferences/` — email category switches.
- `/notifications/admin/email-logs/` — delivery status for principals.
- `/notifications/admin/send-announcement/` — announcement composer.

The shared header bell shows an unread badge and a recent-notifications
dropdown. Sidebar entries are rendered only for authorized roles. All pages use
the existing Tailwind-based design tokens and responsive shell.

---

## 12. Django admin

`Notification`, `EmailLog` and `EmailPreference` are registered with:

- recipient/email search;
- type, status and date filters;
- read-only delivery logs;
- a safe “Retry selected failed emails” action.

Delivery context and provider credentials are not displayed.

---

## 13. Security and production checklist

- Authentication required on all notification APIs.
- Object-level ownership checks on every user notification/log.
- Role checks on administrative endpoints.
- CSRF protection via Django session authentication; use a same-origin client
  or send `X-CSRFToken`.
- Rate limiting and bulk recipient caps for announcements.
- Duplicate-event prevention with `deduplication_key`.
- Transaction-safe dispatch with `transaction.on_commit()` in async mode.
- Validated recipient email addresses.
- SMTP credentials only from environment variables.
- Sanitized delivery error messages; sensitive context keys are stripped.
- Database indexes for recipient/read/status/created-at queries.
- Bounded exponential-backoff retries.
- Health verification with Django check, Redis ping and Celery ping.

Deployment additions:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
systemctl restart studentmanagement
celery -A studentmanagement worker -l info --detach
```

Run the web process and worker under a process manager (systemd/supervisor).

---

## 14. Testing

```bash
python manage.py test notifications
python manage.py test students notifications
```

Tests use the locmem email backend and synchronous dispatch:

- model defaults and preference security bypass;
- service creation, queueing, invalid email and duplicate prevention;
- task success, idempotency and retry path;
- API authentication, pagination, ownership and preferences;
- RBAC denial for students and success for principals;
- HTML notification-center page rendering.

No real email is sent during tests.

---

## 15. Troubleshooting

| Symptom | Check |
|---|---|
| Emails stay `PENDING` | `NOTIFICATIONS_ASYNC_EMAIL`, Redis, Celery worker logs |
| `Connection refused` to Redis | Start Redis and verify `CELERY_BROKER_URL` |
| Gmail authentication fails | Use an App Password, not the account password |
| Emails go to spam | SPF/DKIM/DMARC, verified sender domain, content quality |
| Duplicate emails after retry | Ensure only one worker processes the queue; row locks protect normal retries |
| User receives no email | Check `EmailPreference`, user email address, and `EmailLog.status` |
| `context_data` missing in API | Intentional — logs expose only non-sensitive fields |
| Template error | Check `notifications/templates/notifications/emails/` and the log’s `template_name` |

Operational query examples:

```python
from notifications.models import EmailLog
EmailLog.objects.filter(status='FAILED').count()
EmailLog.objects.filter(status='PENDING', created_at__lt='2026-01-01').count()
```
