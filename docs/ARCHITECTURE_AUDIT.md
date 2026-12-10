# Architecture Audit — Native Django ERP

## 1. Scope

This audit describes the college ERP after the migration from an internal
Django REST Framework API to a fully native, server-rendered Django
application. The frontend design (Nexus / Stitch console) and the public
feature set are preserved.

**Outcome:** no DRF, no internal REST/JSON endpoints, no JWT and no Axios/fetch
calls to the application's own backend. Every state change is a Django view
handling a form POST; every read is a Django view rendering a template.

## 2. Runtime stack

| Layer | Technology |
|---|---|
| Language | Python 3.13 |
| Web framework | Django 6.0 |
| Persistence | Django ORM; SQLite in development, PostgreSQL 16 in production |
| Rendering | Django templates (server-side HTML) |
| Forms / validation | Django Forms and ModelForms |
| Auth | Django session authentication, CSRF, role-based permissions |
| Async work | Celery 5 + Redis (email delivery and scheduled maintenance) |
| Serving | Gunicorn + WhiteNoise behind Nginx |
| Packaging | Docker Compose (`db`, `redis`, `web`, `worker`, `beat`, `nginx`) |

## 3. Application layout

```
studentmanagement/
├── studentmanagement/
│   ├── settings/
│   │   ├── base.py          # shared configuration
│   │   ├── development.py   # DEBUG, wildcard hosts, eager Celery
│   │   └── production.py    # hardening, fail-fast checks, file/console logging
│   ├── health.py            # GET /healthz/ database probe
│   ├── urls.py              # health check + app URLconfs
│   ├── wsgi.py / asgi.py
│   └── celery.py
├── students/                # domain models, legacy portal, auth views
├── notifications/           # in-app centre, email delivery, Celery tasks
├── erp/                     # native console
│   ├── views/               # auth, dashboard, students, faculty, courses,
│   │                        #   fees, grades, reports
│   ├── forms.py             # ModelForms + action forms (replaces serializers)
│   ├── permissions.py       # RBAC matrix, guards, queryset scoping
│   ├── services.py          # business logic and aggregate queries
│   ├── urls.py              # native URL map
│   ├── templates/erp/       # Stitch design templates
│   └── static/erp/          # nexus.css, console.js
├── docker/                  # entrypoint + nginx config
├── docs/                    # this audit, migration report, email system
├── Dockerfile
├── docker-compose.yml
├── gunicorn_config.py
└── requirements.txt
```

Apps were intentionally **not** moved into an `apps/` package: moving Django
apps changes app labels and invalidates migration history. Modularity is
provided by the `erp.views` package, `services.py` and the settings package.

## 4. Request flow

```
Browser
  └─ Nginx ── static/media ──> WhiteNoise / volume
       └─ Gunicorn ──> Django URLconf
            ├─ erp.permissions.module_required  (auth + module/action guard)
            ├─ view (erp/views/*.py)
            │    ├─ scope_* queryset helpers   (object-level security)
            │    ├─ erp.forms.*                (validation)
            │    └─ erp.services.*             (business logic / aggregates)
            ├─ Django ORM ──> PostgreSQL / SQLite
            └─ template (erp/templates/erp/*.html)
                 └─ messages framework + console.js
```

There is no intermediate JSON layer. HTMX is not required for correctness; the
console submits ordinary GET filters and POST forms. Partial templates
(`_table.html`, `_grid.html`) exist so HTMX or fetch-based refreshes can be
added later without changing server contracts.

## 5. URL surface (ERP)

| Area | Representative routes |
|---|---|
| Auth | `/erp/login/`, `/erp/logout/` |
| Dashboard | `/erp/dashboard/` |
| Students | list, new, import, export, bulk, detail, edit, transcript, archive |
| Faculty | list, new, export, workload, edit, archive |
| Courses | list, new, export, detail, edit, archive |
| Fees | list, new, batch, payments, export, detail, edit, pay, waive, remind |
| Grades | list, batch, moderate, publish, export, edit |
| Reports | index, export, activity |

Notifications are served by `/notifications/` (list, detail, read,
mark-all-read, preferences) and principal-only `/notifications/admin/*`
(email logs, retry, announcements).

## 6. Access control

`erp/permissions.py` defines a module → role → actions matrix
(`view`, `create`, `update`, `delete`, `approve`, `export`) for `admin`,
`principal`, `registrar`, `faculty`, `staff`, `accountant`, `librarian`,
`student` and `parent`.

- Navigation only renders links the current role may use.
- `module_required(module, action)` guards every view; anonymous users are
  redirected to the ERP login, authenticated but unauthorised users get 403.
- `scope_students`, `scope_courses`, `scope_grades`, `scope_fees` and
  `scope_payments` restrict querysets for students, parents and faculty, so a
  hidden link is never the only defence.
- Notification views use `role_required('principal')` for delivery logs and
  announcements.
- All mutating endpoints are POST-only and CSRF protected.

## 7. Security posture

Production settings (`studentmanagement.settings.production`):

- `DEBUG=False`; refuses the development `SECRET_KEY`, an empty
  `ALLOWED_HOSTS`, or a wildcard host.
- TLS redirect, secure session/CSRF cookies, HSTS (1 year, subdomains,
  preload), `X-Content-Type-Options`, `Referrer-Policy`,
  `Cross-Origin-Opener-Policy`, `X-Frame-Options: DENY`.
- Trusts `X-Forwarded-Proto` only when `TRUST_PROXY_SSL_HEADER=True`.
- Password validators enabled; sessions expire after 7 days by default.
- Rotating file + console logging for `django`, `students`, `notifications`
  and `erp`; configurable level.
- `GET /healthz/` performs `SELECT 1` and returns 503 if the database is
  unreachable; Docker and Nginx use it for probes.
- Containers run as a non-root `django` user.

## 8. Async email

Email delivery remains Celery-based and is decoupled from HTTP requests.
`NOTIFICATIONS_ASYNC_EMAIL=False` keeps development synchronous; production
enables Redis/Celery. Notification rows and `EmailLog` audit rows survive the
migration unchanged. A PostgreSQL-specific issue in the task's row lock
(`select_for_update()` with a nullable `select_related`) was found during the
production database test and fixed with `select_for_update(of=('self',))`.

## 9. Removed REST surface

Deleted modules and assets:

- `erp/api_views.py`, `erp/serializers.py`, `erp/pagination.py`,
  `erp/page_urls.py`
- `notifications/api_views.py`, `notifications/api_urls.py`,
  `notifications/api_permissions.py`, `notifications/serializers.py`
- `erp/static/erp/js/api.js`, `erp/static/erp/js/app.js`
- DRF app and `REST_FRAMEWORK` settings, `djangorestframework` requirement,
  and all `api/v1/` / `api/notifications/` routes.

No internal `fetch`/`axios` call remains. External CDNs used by the preserved
Stitch design (Tailwind CDN, Google Fonts) are presentation-only.

## 10. Known constraints

- The legacy `/students/` portal is retained for workflows not yet surfaced in
  the ERP console; it is native Django and does not communicate with an API.
- SQLite is the default for local development. PostgreSQL is the configured
  production database and was verified with a full data load and test run.
- Production email requires valid SMTP/provider credentials; with the console
  backend the deploy check reports `notifications.E001` by design.
