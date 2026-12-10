#!/usr/bin/env sh
set -eu

# Only the web container should run migrations/collectstatic. Worker and beat
# containers set RUN_MIGRATIONS=0.
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
fi

exec "$@"
