# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-12

Phase 10: polish and the first stable release. Customers join from a QR code and follow their ticket live, staff call and serve, a hall TV shows the calls, and admins manage branches and see analytics, in English and Arabic.

### Added

- Playwright end-to-end tests that run on every pull request against the Docker stack: a customer on a phone joins, staff call them, and the ticket page and the display board follow live; Arabic switches to right-to-left; admin analytics; staff pages need a login.
- Media workflow that captures the README screenshots and a side-by-side demo GIF (staff screen and phone) from the seeded stack.
- docs/SETUP.md: tools, Docker, local development, every setting, using a real phone, Web Push, tests and troubleshooting.

### Changed

- README rewritten for visitors: demo, screenshots, features, how it works, measured results, quick start and tests.

## [0.9.0] - 2026-12-12

Phase 9: evaluation. The measured results are in docs/EVALUATION.md.

### Added

- Queue simulator that replays realistic days through the production wait estimate and compares the naive and smart models. The smart model cuts the mean error by 11.5% when the admin's defaults are wrong and by 15.8% when a service slows down.
- Locust load test, a WebSocket latency probe and a Lighthouse script for the customer ticket page.
- Evaluation workflow that measures the concurrency proof, coverage, ETA accuracy, load, real-time latency and Lighthouse on a GitHub-hosted runner and uploads the raw results with the hardware.
- CI checks for the simulator and the load tools.
- docs/EVALUATION.md: 0 duplicate or skipped tickets in 10 runs of 20 staff over 1,000 tickets; 288 requests per second without errors at 750 users, saturating between 750 and 1,000 users with the default two workers; p95 real-time latency of 118 ms at 1,000 open sockets; backend coverage 90.9%; Lighthouse mobile Performance 100 and Accessibility 100.

## [0.8.0] - 2026-12-12

Phase 8: smart ETA, analytics, Arabic and English, and Web Push.

### Added

- Estimated wait learns from the last 20 real service times of each service (14 days, each capped at 60 minutes), blended with the admin's default so new services start sensibly.
- Admin analytics: totals, average and 90th percentile wait, average service time, tickets per day, busy hours by weekday and hour in the branch's time zone, per service and per staff member.
- Daily CSV report, one row per ticket, readable in Excel with Arabic names and safe against formula injection.
- Web Push: customers can get "almost your turn" and "your turn" notifications with the page closed, in their language. Push endpoints are limited to known push services. A script creates the VAPID keys.
- Arabic and English for the customer pages, home and not-found pages, with right-to-left layout, Arabic plural forms and a language switch remembered on the device. The display board shows both languages together.
- Analytics tab in the admin panel with a date range, charts, tables and the CSV download.

### Changed

- The admin panel loads only when opened, so customers' phones do not download the chart library.

## [0.7.0] - 2026-12-12

Phase 7: admin panel and QR codes.

### Added

- Admin API for branches, services, counters and staff accounts. Nothing is deleted; services, counters and accounts are deactivated so old tickets and audit rows keep their links. Conflicts return clear `409` codes.
- Queue status: admins open, pause or close a branch, and screens are told at once.
- QR codes for each branch as PNG or SVG, encoding the join link built from the new `PUBLIC_APP_URL` setting.
- Audit log endpoint with branch and action filters and page-by-page loading. Every admin change is recorded.
- Deactivating an account or moving it to another branch ends its counter session.
- Admin panel at `/admin` (admins only): queue status, branch settings, services with Arabic names and hours, counters and the services they serve, staff accounts with password reset, and the audit log.
- Printable QR poster for the branch entrance with a bilingual call to action.

### Fixed

- The fake Redis clock in tests starts at zero, so whole-second TTLs no longer round down.

## [0.6.0] - 2026-12-12

Phase 6: staff dashboard and display board.

### Added

- Staff login page; the token is kept for the browser session and an expired or revoked token sends the user back to login. Redirects after login stay inside the app.
- `GET /staff/branch`: the branch's services and counters, with who works at each counter.
- Missed customers in `GET /staff/queue`: no-shows of the counter that can still be recalled, with the hold time.
- Staff dashboard: choose a free counter, call next, serve, complete, recall, no-show, transfer, recall missed customers with a countdown, a live waiting list that reloads once per burst of events, and keyboard shortcuts (N, S, C, R, X).
- Display board for a hall TV: the latest call large, recent calls, a clock in the branch's time zone, and a chime and highlight for each new call. One click starts it, because browsers require a gesture for sound and full screen.

## [0.5.0] - 2026-12-12

Phase 5: customer app.

### Added

- Join page at `/b/{branch}`: branch status, open services with people waiting and estimated wait, clear messages for closed or paused branches, closed services and rate limits.
- Live ticket page at `/t/{ticket}`: code, status, position, people ahead, estimated wait and now serving, updated over the WebSocket with a connection indicator.
- More time (once) and leave, both with a confirmation step; final states explain what happened; a transferred ticket opens the new one on the same phone.
- Tickets are kept on the device, so a refresh or a new tab keeps them; joining again from the same phone goes to the existing ticket.
- Alerts when almost called and when called: vibration, a Web Audio chime after the customer turns sound on, and the call shown in the tab title. Each alert fires only once.

### Fixed

- The "now serving" query uses `postgresql.distinct_on` instead of a deprecated SQLAlchemy form, and backend tests now fail on SQLAlchemy deprecation warnings.

## [0.4.0] - 2026-12-12

Phase 4: real-time layer.

### Added

- WebSocket endpoints: `/ws/tickets/{id}` for customers (position updates, a one-time "almost your turn" message and the call itself), `/ws/staff` for queue changes and `/ws/display/{slug}` for the hall display.
- Redis pub/sub fan-out: every queue change publishes one event after it commits, and every backend worker forwards it to its own sockets, so several workers stay in sync.
- Heartbeat every 25 seconds, idle sockets closed after 60 seconds, and `resync` to request a full snapshot.
- `GET /branches/{slug}/display` with the tickets being called now.
- Frontend WebSocket client and `useRealtime` hook with exponential backoff, jitter, heartbeat answers and resync after reconnecting.

### Changed

- Customer ticket views are built in batches with a fixed number of queries (one window query for all positions), so pushing an update to many connected customers does not need several queries per customer.

## [0.3.0] - 2026-12-12

Phase 3: queue engine.

### Added

- Join a queue: codes such as `A-001`, numbered per service and restarting each day in the branch's time zone; position, people ahead and estimated wait.
- Concurrency-safe "call next" with `SELECT ... FOR UPDATE SKIP LOCKED`, proven by a test where 20 staff call next at the same time over 1,000 tickets with no duplicates and no skips; concurrent joins always get unique consecutive numbers.
- Ticket actions: recall, serve, complete, no-show with a hold time and automatic expiry, transfer that keeps the queue position, leave, and "more time" (move back 3 places once).
- Staff endpoints for counter sessions, the waiting list, call next and ticket actions; customer endpoints for branch, services, join, ticket status, more time and leave.
- One active ticket per device per branch, and a Redis rate limit on joins per IP address (429 with `Retry-After`, fails open if Redis is down).
- Audit log rows for every staff action and customer leave or more-time, written in the same transaction as the change.

### Changed

- Demo services are open all day so the demo works at any time.
- `created_at` and `started_at` get their value in Python as well as in the database, so async code never reloads them.

## [0.2.0] - 2026-12-11

Phase 2: data model and authentication.

### Added

- SQLAlchemy 2 models for branches, services, counters, users, staff sessions, tickets, daily ticket counters and the audit log.
- Database rules enforced by constraints: one ticket number per service per day, one active ticket per device per branch, one open staff session per counter and per user, valid prefixes and slugs.
- Alembic migrations (async), applied automatically when the backend container starts.
- Argon2id password hashing and JWT access tokens.
- `POST /api/v1/auth/login` and `GET /api/v1/auth/me`, with role-based access dependencies for staff and admin routes.
- Idempotent demo seed (`python -m scripts.seed`): one branch, three services, three counters, one admin and two staff accounts.
- PostgreSQL integration tests that run in a rolled-back transaction, a migration round-trip test and a check that the models match the migrations.

### Changed

- JWT secrets must be at least 32 characters.
- CI fails when the database tests cannot run, and the Docker job seeds the demo data and logs in through nginx.

## [0.1.0] - 2026-12-11

Phase 1: project setup.

### Added

- Monorepo scaffolding: editor settings, environment template, pre-commit hooks (Ruff, Prettier, ESLint), pull request and issue templates.
- Architecture, data model, API reference and decision records for row locking, Redis pub/sub and anonymous ticket tokens.
- FastAPI backend with settings from environment variables, structured JSON logging, request ids, consistent JSON error responses, and liveness and readiness endpoints (`/api/v1/health`, `/api/v1/health/ready`).
- React, TypeScript and Vite frontend with Tailwind CSS, React Router, placeholder pages for each role, a typed API client and a backend status indicator.
- Backend tests with pytest (96% coverage) and frontend tests with Vitest and React Testing Library.
- Multi-stage Dockerfiles, an nginx configuration that proxies the API and WebSockets, and a Docker Compose stack with PostgreSQL 16 and Redis 7.
- GitHub Actions CI: lint, type checks, tests, Docker build and a smoke test of the full stack.

[Unreleased]: https://github.com/Talal-88/dawri/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Talal-88/dawri/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/Talal-88/dawri/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/Talal-88/dawri/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/Talal-88/dawri/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Talal-88/dawri/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Talal-88/dawri/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Talal-88/dawri/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Talal-88/dawri/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Talal-88/dawri/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Talal-88/dawri/releases/tag/v0.1.0
