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
