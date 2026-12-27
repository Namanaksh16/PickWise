#!/bin/sh
# PickWise backend entrypoint: apply database migrations, then start the API server.
set -e

echo "Applying database migrations (alembic upgrade head)..."
alembic upgrade head

# One worker process: the app runs an in-process price-alert scheduler. Celery worker/beat
# services in docker-compose handle scheduled jobs when Redis is configured.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
