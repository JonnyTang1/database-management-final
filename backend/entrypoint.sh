#!/bin/sh
set -e

echo "Waiting for PostgreSQL at ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432}..."
python - <<'PY'
import os, sys, time
import psycopg

for i in range(60):
    try:
        psycopg.connect(
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ.get("POSTGRES_HOST", "db"),
            port=os.environ.get("POSTGRES_PORT", "5432"),
            connect_timeout=3,
        ).close()
        print("PostgreSQL is available.")
        sys.exit(0)
    except psycopg.OperationalError:
        time.sleep(1)
print("PostgreSQL not available after 60s", file=sys.stderr)
sys.exit(1)
PY

# migrate / collectstatic / superuser 只由 web 執行；其他背景行程請設 RUN_STARTUP_TASKS=0
if [ "${RUN_STARTUP_TASKS:-1}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput

    # 使用者以 email 登入（USERNAME_FIELD = email），另需姓名 DJANGO_SUPERUSER_NAME
    if [ -n "$DJANGO_SUPERUSER_EMAIL" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ] && [ -n "$DJANGO_SUPERUSER_NAME" ]; then
        python manage.py createsuperuser --noinput 2>/dev/null \
            && echo "Superuser created." \
            || echo "Superuser already exists, skipped."
    fi
fi

exec "$@"
