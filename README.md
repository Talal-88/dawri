# Dawri

[![CI](https://github.com/Talal-88/dawri/actions/workflows/ci.yml/badge.svg)](https://github.com/Talal-88/dawri/actions/workflows/ci.yml)
[![Evaluation](https://github.com/Talal-88/dawri/actions/workflows/evaluation.yml/badge.svg)](https://github.com/Talal-88/dawri/actions/workflows/evaluation.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Dawri (Arabic for "my turn") is a virtual queue system for banks, clinics, telecom shops and
government service centres. Customers scan a QR code, take a ticket on their phone and follow
their place in line live, so they can wait anywhere nearby instead of standing in a crowded
hall. Staff call the next customer from a dashboard, a TV shows who is called, and admins see
how long people wait.

![Staff calling customers while the customer's phone follows live](docs/images/demo.gif)

## Screenshots

| Join (phone) | Live ticket | Arabic, right to left |
|---|---|---|
| ![Join page](docs/images/join.png) | ![Ticket page](docs/images/ticket.png) | ![Ticket page in Arabic](docs/images/ticket-ar.png) |

| Staff dashboard | Display board |
|---|---|
| ![Staff dashboard](docs/images/staff.png) | ![Display board](docs/images/display.png) |

![Admin analytics](docs/images/analytics.png)

## Features

| For | What it does |
|---|---|
| Customers | Join from a QR code without an account, see position, people ahead, estimated wait and now serving live, ask for more time once, leave. Sound, vibration and Web Push alerts when almost called and when called. Arabic or English with a right-to-left layout |
| Staff | Pick a counter, call next, serve, complete, recall, no-show with a hold time, transfer to another service keeping the place in line, keyboard shortcuts |
| Hall TV | Full-screen board with the latest call, recent calls and a chime, in English and Arabic together |
| Admins | Open, pause or close the queue; manage branches, services with opening hours, counters and staff; QR code and printable poster; audit log; analytics and a daily CSV report |
| Estimated wait | Learns from the last 20 real service times of each service, blended with the admin's default |

## How it works

```mermaid
flowchart LR
  C[Customer phone] & S[Staff dashboard] & D[Display TV] & A[Admin panel] -->|REST + WebSocket| N[Nginx]
  N --> W1[FastAPI worker] & W2[FastAPI worker]
  W1 & W2 --> P[(PostgreSQL 16)]
  W1 & W2 <-->|pub/sub, rate limits| R[(Redis 7)]
```

- **Concurrency-safe calling.** "Call next" locks the next ticket with
  `SELECT ... FOR UPDATE SKIP LOCKED`, so 20 staff pressing it at the same moment never get the
  same customer or skip one ([ADR 0001](docs/adr/0001-row-locking-for-call-next.md)).
- **Real time across workers.** Every queue change is published to Redis; each worker pushes
  it to its own WebSocket clients, with heartbeats, reconnects and resync
  ([ADR 0002](docs/adr/0002-redis-pubsub-for-websocket-fanout.md)).
- **No customer accounts.** A ticket belongs to the device that holds its random token; the
  server stores only a hash ([ADR 0003](docs/adr/0003-anonymous-ticket-tokens.md)).
- **Clean layers.** Routes, services (business rules), repositories (queries) and schemas are
  separate, so the rules are tested without HTTP. Details in
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

Measured on GitHub-hosted runners (4 vCPU) by the [Evaluation workflow](.github/workflows/evaluation.yml).
Method, hardware and the commands to measure again: [docs/EVALUATION.md](docs/EVALUATION.md).

| What | Result |
|---|---|
| Concurrency | 0 duplicate and 0 skipped tickets in 10 runs of 20 staff over 1,000 tickets |
| Load (Locust) | 288 requests/s without errors at 750 users; the default two workers saturate between 750 and 1,000 users |
| Real-time latency | p95 118 ms from "call next" to the update, with 1,000 open sockets |
| Wait estimate | 11.5% lower error than fixed minutes per person when the admin's defaults are wrong, 15.8% when a service slows down |
| Test coverage | Backend 90.9%, frontend 94.6% (lines) |
| Lighthouse, ticket page on a phone | Performance 100, Accessibility 100 |

## Quick start (Docker, PowerShell)

```powershell
git clone https://github.com/Talal-88/dawri.git
cd dawri
Copy-Item .env.example .env
docker compose up --build -d --wait
docker compose exec backend python -m scripts.seed
```

| Open | To |
|---|---|
| http://localhost:8080/b/demo | Take a ticket (use a narrow window or your phone) |
| http://localhost:8080/staff | Call it, as `staff1@dawri.test` |
| http://localhost:8080/display/demo | See the hall TV |
| http://localhost:8080/admin | Manage the branch, as `admin@dawri.test` |
| http://localhost:8000/docs | Browse the API |

Passwords are `SEED_STAFF_PASSWORD` and `SEED_ADMIN_PASSWORD` in `.env`. Local development
without Docker for the apps, Web Push keys, every setting and troubleshooting are in the
[setup guide](docs/SETUP.md).

## Tests

| Suite | Command | Runs in CI |
|---|---|---|
| Backend: unit and integration (PostgreSQL, Redis) | `cd backend; uv run pytest` | Every pull request |
| Frontend: components and hooks | `cd frontend; npm test` | Every pull request |
| End to end: phone, staff and TV together (Playwright) | `cd frontend; npx playwright test` | Every pull request, against the Docker stack |
| Simulator and load tools | `uv run pytest` in `simulator` and `load-tests` | Every pull request |
| Evaluation: load, latency, Lighthouse, coverage | `gh workflow run evaluation.yml` | On demand |

Lint and types: Ruff and mypy (strict) for Python, ESLint, Prettier and TypeScript for the
frontend, also as pre-commit hooks.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic |
| Data | PostgreSQL 16, Redis 7 |
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router, i18next, Recharts |
| Testing | pytest, Vitest, React Testing Library, Playwright, Locust, Lighthouse |
| DevOps | Docker Compose, Nginx, GitHub Actions, uv |

## Documentation

- [Setup guide](docs/SETUP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Evaluation results](docs/EVALUATION.md)
- [Decision records](docs/adr)
- [Changelog](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).
