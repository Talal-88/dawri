# Dawri

[![CI](https://github.com/Talal-88/dawri/actions/workflows/ci.yml/badge.svg)](https://github.com/Talal-88/dawri/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Dawri (Arabic for "my turn") is a web-based virtual queue management system for banks, clinics, telecom shops and government service centres.

Customers scan a QR code, take a ticket on their phone and follow their position and estimated wait in real time, so they can wait anywhere nearby. Staff call the next customer from a dashboard, a display board shows the called tickets, and admins manage branches and see analytics.

This project is under active development.

## Features so far

| Area | What works |
|---|---|
| Customer | Join a queue at `/b/{branch}`, follow position, people ahead, estimated wait and now serving live at `/t/{ticket}`, take more time once, leave, follow a transfer. The ticket survives a refresh. Sound, vibration and tab-title alerts when almost called and when called, and optional Web Push notifications that arrive with the page closed. Arabic or English with right-to-left layout |
| Staff | Log in at `/login`, pick a free counter, call next (N), serve (S), complete (C), recall (R), no-show (X), transfer, recall missed customers during the hold time, live waiting list |
| Display board | Full-screen `/display/{branch}` for a hall TV: latest call large, recent calls, clock in the branch's time zone, chime and highlight for each call, texts in English and Arabic together |
| Admin | `/admin` for admins: open, pause or close the queue, manage branches, services and hours, counters and staff accounts, download the branch QR code or print a QR poster, browse the audit log, analytics (totals, average and 90th percentile wait, tickets per day, busy hours, per service and per staff) and a daily CSV report |
| Estimated wait | Learned from the last 20 real service times of each service, blended with the admin's default so new services start sensibly |
| Queue engine | Daily numbering per service, concurrency-safe "call next" (`SKIP LOCKED`), recall, serve, no-show with hold and expiry, transfer keeping the place in line |
| Real time | WebSockets for customers, staff and display, fanned out through Redis pub/sub, with heartbeat, reconnect and resync |
| Protection | One active ticket per device per branch, rate-limited joins, audit log of staff and admin actions |

Try it after seeding: open http://localhost:8080/display/demo on one screen, http://localhost:8080/b/demo in a narrow window to take a ticket, and http://localhost:8080/staff (log in as `staff1@dawri.test`) to call it. Log in as `admin@dawri.test` at http://localhost:8080/admin to set up branches and print the QR poster. Set `PUBLIC_APP_URL` in `.env` to the address customers reach, because the QR code encodes it.

## Web Push (optional)

Push alerts need a VAPID key pair. Create one and paste both lines into `.env`, then restart the backend:

```powershell
cd backend
uv run python scripts/generate_vapid_keys.py
```

Browsers allow push only on `https://` or `localhost`. Without keys the app works the same, just without the push button.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic |
| Data | PostgreSQL 16, Redis 7 |
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router |
| Testing | pytest, Vitest, React Testing Library, Playwright, Locust |
| DevOps | Docker Compose, GitHub Actions |

## Quick start with Docker (PowerShell)

```powershell
git clone https://github.com/Talal-88/dawri.git
cd dawri
Copy-Item .env.example .env
docker compose up --build -d
```

| URL | What |
|---|---|
| http://localhost:8080 | Web app |
| http://localhost:8000/docs | API documentation |
| http://localhost:8000/api/v1/health/ready | Readiness check |

Database migrations run automatically when the backend container starts. Load the demo branch and accounts:

```powershell
docker compose exec backend python -m scripts.seed
```

| Account | Role | Password (from `.env`) |
|---|---|---|
| admin@dawri.test | Admin | `SEED_ADMIN_PASSWORD` |
| staff1@dawri.test, staff2@dawri.test | Staff | `SEED_STAFF_PASSWORD` |

Stop everything with `docker compose down`.

## Local development

Run only the databases in Docker and the apps on your machine:

```powershell
docker compose up -d postgres redis
```

Backend, in one terminal:

```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

Install the Git hooks once:

```powershell
uv tool install pre-commit
pre-commit install
```

## Evaluation tools

| Tool | What it measures | Run |
|---|---|---|
| [simulator](simulator) | How close the estimated wait is to the real wait, naive vs smart model | `cd simulator; uv sync; uv run python -m dawri_sim` |
| [load-tests](load-tests) | Requests per second and latency with Locust, and the time from "call next" to the update on customers' pages | Needs the Docker stack, see its README |
| `frontend/scripts/lighthouse-ticket.mjs` | Lighthouse scores of the customer ticket page on a simulated phone | `node scripts/lighthouse-ticket.mjs --base http://localhost:8080` |
| `backend/tests/test_concurrency.py` | 20 staff calling "next" at once over 1,000 tickets: no duplicates, none skipped | Part of `uv run pytest` (needs PostgreSQL) |

The [Evaluation workflow](.github/workflows/evaluation.yml) runs all of them on a GitHub-hosted runner (Actions tab, or `gh workflow run evaluation.yml`) and uploads the results. The measured numbers are in [docs/EVALUATION.md](docs/EVALUATION.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Evaluation results](docs/EVALUATION.md)
- [Decision records](docs/adr)
- [Changelog](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).
