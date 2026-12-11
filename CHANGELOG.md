# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/V0ID-8/dawri/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/V0ID-8/dawri/releases/tag/v0.1.0
