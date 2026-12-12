# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/Talal-88/dawri/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Talal-88/dawri/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Talal-88/dawri/releases/tag/v0.1.0
