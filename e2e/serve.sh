#!/usr/bin/env bash
# Starts Django on a throwaway database for the Playwright suite.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${1:-8765}"
PY="${PYTHON:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3

export GALLE_DEBUG=1
if [ -n "${GALLE_E2E_DATABASE_URL:-}" ]; then
    # a PostgreSQL database set aside for this: everything in it is deleted
    export DATABASE_URL="$GALLE_E2E_DATABASE_URL"
    "$PY" manage.py migrate --noinput -v 0
    "$PY" manage.py flush --noinput -v 0
else
    # never the database of the developer, whatever the environment says
    unset DATABASE_URL
    export GALLE_DB_PATH="${TMPDIR:-/tmp}/galle-e2e-$PORT.sqlite3"
    rm -f "$GALLE_DB_PATH"
    "$PY" manage.py migrate --noinput -v 0
fi
"$PY" manage.py seed_demo
exec "$PY" manage.py runserver --noreload "127.0.0.1:$PORT"
