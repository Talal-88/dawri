#!/bin/sh
# Apply database migrations, then start the given command (uvicorn by default).
set -e

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  echo "Applying database migrations"
  alembic upgrade head
fi

exec "$@"
