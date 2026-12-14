#!/bin/sh
# Container entrypoint: bring the schema up to date, then run the command
# (gunicorn by default, or whatever `docker compose run web ...` passes).
set -e

# On by default. Turn it off when several containers share one database and
# migrations run as a separate deploy step instead.
if [ "${DJANGO_MIGRATE_ON_START:-true}" = "true" ]; then
    python manage.py migrate --noinput
fi

exec "$@"
