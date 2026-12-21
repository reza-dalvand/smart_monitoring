#!/usr/bin/env bash
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec gunicorn core.wsgi:application \
  --bind 0.0.0.0:8010 \
  --workers 3 --threads 4 \
  --timeout 180 --graceful-timeout 30 \
  --access-logfile - --error-logfile -