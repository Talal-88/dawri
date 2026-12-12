# Setup guide

Step by step, on Windows 11 with PowerShell. The same commands work on macOS and Linux, except
where noted.

## 1. Install the tools

| Tool | Why | Check |
|---|---|---|
| [Git](https://git-scm.com) | Get the code | `git --version` |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | PostgreSQL, Redis and the whole stack | `docker compose version` |
| [uv](https://docs.astral.sh/uv/) | Python 3.12 and the backend packages (only for local development) | `uv --version` |
| [Node.js 24](https://nodejs.org) | The frontend (only for local development) | `node --version` |

Docker alone is enough to run Dawri. uv and Node.js are needed to change the code.

## 2. Run everything with Docker

```powershell
git clone https://github.com/Talal-88/dawri.git
cd dawri
Copy-Item .env.example .env
docker compose up --build -d --wait
docker compose exec backend python -m scripts.seed
```

- `--wait` returns once PostgreSQL, Redis, the API and the web app all report healthy.
- Database migrations run automatically when the backend container starts.
- The seed script creates the demo branch (`demo`, three services, three counters) and three
  accounts. Running it again changes nothing.

| Account | Role | Password |
|---|---|---|
| admin@dawri.test | Admin | `SEED_ADMIN_PASSWORD` in `.env` |
| staff1@dawri.test, staff2@dawri.test | Staff | `SEED_STAFF_PASSWORD` in `.env` |

Try a full round:

1. Open http://localhost:8080/display/demo on one screen and press **Start display**.
2. Open http://localhost:8080/b/demo in a narrow window (or on your phone, see section 5) and
   take a ticket.
3. Open http://localhost:8080/staff in another browser profile, log in as `staff1@dawri.test`,
   pick Counter 1 and press **Call next**. The ticket page and the display board change at once.

Stop with `docker compose down`. Add `-v` to also delete the database.

## 3. Develop locally

Run only the databases in Docker and the apps on your machine, with live reload.

```powershell
docker compose up -d postgres redis
```

Backend, in one terminal (API on http://localhost:8000):

```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload
```

Frontend, in a second terminal (app on http://localhost:5173; it forwards `/api` and `/ws` to
the backend):

```powershell
cd frontend
npm install
npm run dev
```

Install the Git hooks once, so lint and format run before every commit:

```powershell
uv tool install pre-commit
pre-commit install
```

## 4. Settings

All settings come from environment variables. The backend reads `.env` (copy `.env.example`)
when it runs on your machine. In Docker, the backend gets only the variables listed under
`backend: environment:` in `docker-compose.yml`, filled from `.env`; add a line there to pass
another one.

| Variable | Default | Meaning |
|---|---|---|
| `APP_ENV` | `development` | `development`, `test` or `production` |
| `LOG_LEVEL` | `INFO` | Log level; logs are JSON lines |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `dawri` | Database account and name |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `localhost`, `5432` | Where the backend finds PostgreSQL (`postgres` inside Docker) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis for real-time events and rate limits |
| `JWT_SECRET` | development value | Signs staff logins. At least 32 characters; set a random one outside development |
| `JWT_EXPIRE_MINUTES` | `480` | How long a staff login lasts |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated web addresses allowed to call the API |
| `PUBLIC_APP_URL` | `http://localhost:8080` | The address customers open; printed in the QR codes |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | empty | Web Push keys (section 6); empty turns push off |
| `PUSH_ALLOWED_HOSTS` | the big browser push services | Comma-separated hosts push messages may be sent to |
| `JOIN_RATE_LIMIT`, `JOIN_RATE_WINDOW_SECONDS` | `10`, `60` | Joins allowed per IP address per window |
| `WEB_CONCURRENCY` | `2` | API worker processes in Docker |
| `SEED_ADMIN_PASSWORD`, `SEED_STAFF_PASSWORD` | demo values | Passwords of the demo accounts the seed script creates |

Generate a random JWT secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 5. Use a real phone

Phones on the same Wi-Fi can reach the Docker stack through your computer's address.

1. Find your computer's IP address: `ipconfig` (look for IPv4 Address, for example
   `192.168.1.20`).
2. In `.env`, set `PUBLIC_APP_URL=http://192.168.1.20:8080`. (Nginx serves the app and the API
   from the same address, so no CORS change is needed.)
3. Restart: `docker compose up -d`.
4. Open the admin panel, download the branch QR code and scan it with the phone.

Windows may ask to allow Docker through the firewall the first time; allow it on private
networks.

## 6. Web Push (optional)

Push alerts reach the customer even when the ticket page is closed. They need a VAPID key pair:

```powershell
cd backend
uv run python scripts/generate_vapid_keys.py
```

Paste both printed lines into `.env` and restart the backend. Browsers allow push only on
`https://` addresses and on `localhost`, so a phone on your Wi-Fi (section 5) shows no push
button; everything else works the same.

## 7. Run the tests

| What | Command | Needs |
|---|---|---|
| Backend | `cd backend; uv run pytest` | PostgreSQL and Redis running (without them the database tests are skipped) |
| Backend lint and types | `uv run ruff check .; uv run mypy` | |
| Frontend | `cd frontend; npm test` | |
| Frontend lint and types | `npm run lint; npm run typecheck` | |
| End to end | `cd frontend; npx playwright install chromium; npx playwright test` | The Docker stack running and seeded |
| Simulator | `cd simulator; uv sync; uv run pytest` | |
| Load tools | `cd load-tests; uv sync; uv run pytest` | |

The evaluation (load test, latency, Lighthouse) is described in [EVALUATION.md](EVALUATION.md).

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `docker compose up` says a port is in use | Something else uses 5432, 6379, 8000 or 8080. Stop it, set `POSTGRES_PORT` in `.env` for 5432, or change the other port mappings in `docker-compose.yml` |
| `failed to connect to the docker API` | Docker Desktop is not running. Start it and wait until it says "Engine running" |
| Login says the email or password is wrong | Run the seed script; the passwords are the `SEED_*` values in `.env` at the time it ran |
| The ticket page shows "Reconnecting" | The WebSocket cannot reach the backend. Check `docker compose ps` and `docker compose logs backend` |
| Joining says "Too many attempts from this network" | The join rate limit (10 per minute per IP) was reached. Wait a minute, or raise `JOIN_RATE_LIMIT` for testing |
| The QR code opens the wrong address | Set `PUBLIC_APP_URL` to the address customers can reach and restart |
| Backend tests are all skipped | PostgreSQL and Redis are not running: `docker compose up -d postgres redis` |
