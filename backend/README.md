# Dawri backend

FastAPI service for the Dawri virtual queue system.

## Requirements

- Python 3.12 (installed automatically by uv)
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 16 and Redis 7 (start them with Docker Compose from the repository root)

## Setup (PowerShell)

```powershell
cd backend
uv sync
```

## Database migrations

Start PostgreSQL (`docker compose up -d postgres redis` from the repository root), then:

```powershell
uv run alembic upgrade head
```

After changing a model, create a migration and review it before committing:

```powershell
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic upgrade head
```

Never change the database by hand. `tests/test_migrations.py` fails if the models and the migrations drift apart.

## Run the API

```powershell
uv run uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API documentation.

## Quality checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
```

Tests that need PostgreSQL use a separate `dawri_test` database, which is recreated on every run. They are skipped when PostgreSQL is not running. Set `$env:REQUIRE_DB = "1"` to make them fail instead, as CI does.
