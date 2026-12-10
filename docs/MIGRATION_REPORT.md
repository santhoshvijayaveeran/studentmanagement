# Migration Report — REST → Native Django

**Branch:** `native-django-migration`
**Date:** 2026-12-10
**Result:** PASS — application runs natively on Django templates/forms/ORM with
no internal REST API, DRF or JWT. All automated tests and the end-to-end smoke
matrix pass; the Docker/PostgreSQL production stack was built and exercised.

---

## 1. What changed

### Removed

| Item | Detail |
|---|---|
| DRF | `rest_framework` app, `REST_FRAMEWORK` settings, `djangorestframework` requirement |
| ERP API views | `erp/api_views.py`, `erp/serializers.py`, `erp/pagination.py`, `erp/page_urls.py` |
| Notification API | `notifications/api_views.py`, `api_urls.py`, `api_permissions.py`, `serializers.py` |
| Client API layer | `erp/static/erp/js/api.js`, `erp/static/erp/js/app.js` |
| URL prefixes | `/api/v1/`, `/api/notifications/` |

### Added / rewritten

- `erp/views/` package: `auth`, `dashboard`, `students`, `faculty`, `courses`,
  `fees`, `grades`, `reports`, `common`.
- `erp/forms.py`: ModelForms and action forms replacing serializers.
- `erp/permissions.py`: pure-Django RBAC, guards and queryset scoping.
- `erp/urls.py`: native CRUD/action routes.
- `erp/static/erp/js/console.js`: sidebar, confirm dialogs, filter auto-submit,
  select-all (no network calls to the backend).
- Stitch templates rewritten under `erp/templates/erp/`; flat legacy ERP page
  templates removed.
- `notifications` views/templates converted to server-rendered pages.
- `studentmanagement/settings/` package: `base`, `development`, `production`;
  `settings_prod.py` kept as a compatibility alias.
- `studentmanagement/health.py` + `/healthz/` endpoint.
- `Dockerfile`, `docker/entrypoint.sh`, `docker/nginx.conf`,
  `docker-compose.yml`.
- `.env.example` deployment/settings section; README and architecture docs.
- Tests rewritten from DRF `APIClient` to the Django test client and service
  assertions.

### Preserved

- All 29 domain models and migrations `0001`–`0015`.
- Existing data (students, faculty, courses, fees, grades, users,
  notifications).
- Stitch visual design (`nexus.css`, layout, typography, colour tokens).
- Legacy `/students/` portal and Django admin.
- Email/Celery notification stack.

---

## 2. Verification evidence

### 2.1 Static checks

| Check | Result |
|---|---|
| `python manage.py check` | PASS — 0 issues |
| `python manage.py makemigrations --check --dry-run` | PASS — no changes detected |
| Grep for `rest_framework`, `APIClient`, `api/v1`, `api/notifications` | PASS — none in code, templates, JS or requirements |
| Production `manage.py check --deploy` | PASS — only environment warnings (`W004` Gmail from-address, `W006` non-HTTPS local URL) |

### 2.2 Automated tests

| Suite | Database | Result |
|---|---|---|
| `python manage.py test` (full project) | SQLite | **127 tests, OK** |
| `python manage.py test erp notifications` | SQLite | **70 tests, OK** |
| `docker compose exec web python manage.py test erp notifications` | PostgreSQL 16 | **70 tests, OK** |

Coverage includes auth redirects, RBAC 403s, student/parent/faculty scoping,
student CRUD/import/bulk actions, faculty/course CRUD, invoicing and payments,
waivers and reminders, batch invoicing, grade entry/moderation/publish,
exports, department-code normalisation, notification scoping/preferences,
announcements and principal-only pages.

### 2.3 Page smoke test (GET)

37 URLs exercised with an authenticated admin against the real database:
dashboard, all list/detail/create/edit pages, workload, transcript, payments,
batch forms, reports, activity log, notification centre/preferences/admin
pages, all CSV exports and `/healthz/`.

**Result:** 37/37 returned HTTP 200.

### 2.4 Workflow smoke test (POST)

30 end-to-end actions were executed through the real URLconf with the Django
test client; the database was restored from a backup afterwards.

| Workflow | Result |
|---|---|
| Student create / edit / archive | PASS |
| Student CSV import (dedupe) | PASS |
| Bulk notify / assign advisor / change status / regenerate transcripts | PASS |
| Faculty create / edit / archive | PASS |
| Course create / edit / archive | PASS |
| Invoice create / edit | PASS |
| Payment recording (partial) | PASS |
| Fee reminder / waiver | PASS |
| Batch invoicing | PASS |
| Grade edit | PASS |
| Grade moderation / publish | PASS |
| Batch grade entry | PASS |
| Notification mark read / mark all read | PASS |
| Email preferences | PASS |
| Principal announcement | PASS |
| Student role directory scoped (no foreign rows) | PASS |
| Student blocked from principal email logs (403) | PASS |

**Result:** 30/30 PASS.

### 2.5 Docker / PostgreSQL production stack

`docker compose up -d --build` started `db`, `redis`, `web` (Gunicorn),
`worker` (Celery), `beat` and `nginx`.

| Check | Result |
|---|---|
| Migrations applied on container start | PASS (all migrations through `0015`) |
| `collectstatic` + WhiteNoise manifest | PASS (132 files copied, 396 post-processed) |
| `/healthz/` through Nginx | 200 `{"status": "ok"}` |
| Static asset through Nginx | 200 `text/css` |
| ERP login → dashboard | 302 → 200 |
| Dashboard / students / faculty / courses / fees / grades / reports | all 200 |
| Login page | 200 |
| Full data load into PostgreSQL | PASS — 7 students, 2 faculty, 4 courses, 10 fees, 6 grades, 8 users, 44 notifications |
| Sequence reset after load | PASS |

Data migration procedure used:

```bash
python manage.py dumpdata --natural-foreign --natural-primary \
  --exclude notifications.emailpreference -o fulldata.json
# target database already migrated
python manage.py flush --noinput
python manage.py loaddata fulldata.json
python manage.py sqlsequencereset students notifications auth admin | psql ...
```

`notifications.emailpreference` is excluded because creating a `users.User`
automatically creates the preference row through a signal; preferences were
restored afterwards from the untrimmed dump.

---

## 3. Defects found and fixed during verification

| # | Symptom | Root cause | Fix | Status |
|---|---|---|---|---|
| 1 | Test client received `Invalid HTTP_HOST: testserver` | development `ALLOWED_HOSTS` from `.env` omitted `testserver` | append `testserver` in development settings | FIXED |
| 2 | Faculty create accepted `CS` but form re-rendered (200) | registry codes not normalised by the choice field; optional numeric fields were required | `CaseInsensitiveChoiceField` + `legacy_department_code`; optional fields relaxed | FIXED |
| 3 | Settings split looked for SQLite in the package directory | `BASE_DIR` one level too shallow after adding `settings/` | `BASE_DIR = ...parent.parent.parent` | FIXED |
| 4 | Nginx exited with `permission denied` on `default.conf` | SELinux context on Fedora bind mount | mount option `:ro,z` | FIXED |
| 5 | `/healthz/` through Nginx returned 400 `Invalid HTTP_HOST: studentmanagement` | health location used `proxy_pass` without `proxy_set_header Host` | added Host/forwarded headers | FIXED |
| 6 | Celery email task failed on PostgreSQL with `FOR UPDATE cannot be applied to the nullable side of an outer join` | `select_for_update()` combined with nullable `select_related('notification')` | `select_for_update(of=('self',))` | FIXED |
| 7 | Gunicorn control socket error `/nonexistent` | system user home directory | `ENV HOME=/app` in the image | FIXED |
| 8 | Tracked `__pycache__` files in git | artifacts committed previously | removed from the index (already in `.gitignore`) | FIXED |

---

## 4. Final status by area

| Area | Status |
|---|---|
| Internal REST API removed | PASS |
| DRF/JWT/Axios/fetch removed | PASS |
| Native CRUD (students/faculty/courses/fees/grades) | PASS |
| Forms, validation, messages, pagination, filtering | PASS |
| RBAC and object-level scoping | PASS |
| CSV import/export | PASS |
| Fee payments, waivers, reminders, batch invoicing | PASS |
| Grade moderation and publishing | PASS |
| Reports and activity log | PASS |
| Notification centre, preferences, announcements, retry | PASS |
| SQLite development database | PASS |
| PostgreSQL 16 production database | PASS |
| Docker Compose + Gunicorn + Nginx | PASS |
| Health check, logging, security hardening | PASS |
| Documentation and README | PASS |

## 5. Unresolved / operational notes

- Production must supply a real `SECRET_KEY`, `ALLOWED_HOSTS`, database
  credentials and SMTP/provider credentials. The deploy check intentionally
  reports `notifications.E001` while the console email backend is active.
- `W004` (Gmail `DEFAULT_FROM_EMAIL` mismatch) and `W006` (non-HTTPS
  `FRONTEND_BASE_URL`) are configuration warnings, not code defects; both
  disappear with production email and HTTPS values.
- HTMX is optional and not vendored. Filtering uses normal GET navigation and
  partial templates are ready for a future progressive-enhancement pass.
- The legacy `/students/` portal remains available by design; it is native
  Django and does not use an API.
