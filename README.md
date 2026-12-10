# Student Management System (Nexus ERP)

A native Django college ERP for students, faculty, courses, fees, grades,
reports and email notifications. The application is fully server rendered:
there is **no internal REST/JSON API, no DRF and no JWT**. All state changes go
through Django views, forms, the ORM, session authentication and the messages
framework.

## Stack

- Python 3.13 / Django 6.0
- Django templates, ModelForms, ORM, sessions, CSRF and messages
- SQLite for local development, PostgreSQL 16 in production
- Celery + Redis for asynchronous email (optional in development)
- Gunicorn + WhiteNoise + Nginx, orchestrated with Docker Compose

## Features

- **Executive dashboard** — enrolment, attendance, GPA, fee collection, at-risk
  students and an activity feed.
- **Students** — directory with search/filter/sort/pagination, dossiers,
  transcripts, create/edit/archive, CSV import/export and bulk actions
  (notification, advisor assignment, transcript regeneration, status change).
- **Faculty** — directory, workload view, create/edit/archive, CSV export.
- **Courses** — catalogue, detail/roster/gradebook, create/edit/archive, CSV
  export.
- **Fees** — invoice list and detail, payments, waivers, reminders, batch
  invoicing, payments ledger, CSV export.
- **Grades** — gradebook, batch component entry, moderation, publishing, CSV
  export.
- **Reports** — academic and finance analytics, audit trail, CSV exports.
- **Notifications** — in-app centre, email preferences and principal-only
  delivery logs / announcements.
- **Legacy portal** — the original `/students/` pages remain available for
  workflows not yet surfaced in the ERP console.

## Project layout

```
studentmanagement/
├── studentmanagement/
│   ├── settings/            # base / development / production split
│   ├── urls.py              # health check + app includes
│   └── health.py
├── students/                # core models, legacy portal, auth
├── notifications/           # email + in-app notifications
├── erp/                     # native console: views/, forms, services, templates
│   ├── views/               # auth, dashboard, students, faculty, courses, fees, grades, reports
│   ├── forms.py             # ModelForms and action forms
│   ├── permissions.py       # RBAC matrix, view guards, queryset scoping
│   ├── services.py          # business logic and aggregate queries
│   └── templates/erp/       # Stitch design templates
├── docker/                  # entrypoint + nginx config
├── docs/
├── Dockerfile
├── docker-compose.yml
├── gunicorn_config.py
└── requirements.txt
```

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional; sensible defaults are built in
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open:

- ERP console: <http://127.0.0.1:8000/erp/>
- Legacy portal: <http://127.0.0.1:8000/students/>
- Django admin: <http://127.0.0.1:8000/admin/>

`manage.py`, `wsgi.py` and `asgi.py` default to
`studentmanagement.settings.development`.

## Production (Docker Compose)

1. Create `.env` from `.env.example` and set at minimum:

   ```dotenv
   DJANGO_SETTINGS_MODULE=studentmanagement.settings.production
   SECRET_KEY=<long-random-value>
   DEBUG=False
   ALLOWED_HOSTS=erp.example.edu
   CSRF_TRUSTED_ORIGINS=https://erp.example.edu
   DB_NAME=studentmanagement
   DB_USER=studentmanagement
   DB_PASSWORD=<strong-password>
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST_USER=...
   EMAIL_HOST_PASSWORD=...
   ```

2. Start the stack:

   ```bash
   docker compose up -d --build
   docker compose exec web python manage.py createsuperuser
   ```

Services: `db` (PostgreSQL 16), `redis`, `web` (Gunicorn), `worker` (Celery),
`beat` (Celery beat) and `nginx`. The web container runs migrations and
`collectstatic` on start; worker/beat set `RUN_MIGRATIONS=0`.

For a non-Docker deployment use `gunicorn_config.py` with
`DJANGO_SETTINGS_MODULE=studentmanagement.settings.production`, the provided
`nginx_studentmanagement.conf` and `systemd_studentmanagement.service`.

## Data migration (SQLite → PostgreSQL)

```bash
python manage.py dumpdata --natural-foreign --natural-primary \
  --exclude notifications.emailpreference \
  --exclude contenttypes --exclude auth.permission -o backup.json

# with production settings pointing at PostgreSQL
python manage.py migrate
python manage.py loaddata backup.json
python manage.py sqlsequencereset students notifications | python manage.py dbshell
```

`notifications.emailpreference` is excluded because creating a user
automatically creates its preference row through a signal. Restore any
non-default preference values afterwards if required.

Always take a filesystem backup of `db.sqlite3` and `media/` first, then verify
counts (`Student`, `Fee`, `Payment`, `Grade`) and the dashboard aggregates.
This procedure was exercised against PostgreSQL 16: 7 students, 2 faculty,
4 courses, 10 fees and 6 grades loaded successfully.

## Access control

`erp/permissions.py` defines a module/action matrix (`view`, `create`, `update`,
`delete`, `approve`, `export`) for roles `admin`, `principal`, `registrar`,
`faculty`, `staff`, `accountant`, `librarian`, `student` and `parent`.
`module_required` guards every view and `scope_*` helpers restrict querysets so
a hidden link is never the only defence.

## Testing

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The suite covers authentication, RBAC/scoping, fee and grade workflows, exports,
department-code normalisation, notification delivery and principal-only pages.

## Health check

`GET /healthz/` returns `{"status": "ok"}` when the database is reachable and
HTTP 503 otherwise. Docker and Nginx use it for health probes.

## Documentation

- [Architecture audit](docs/ARCHITECTURE_AUDIT.md)
- [Email / notification system](docs/EMAIL_NOTIFICATION_SYSTEM.md)
- [Migration report](docs/MIGRATION_REPORT.md)
