# Dawri load tests

Two tools that measure the running Docker Compose stack:

- `locustfile.py`: Locust scenarios. Customers join once, then look at their ticket, the service
  list and the display data every 1 to 3 seconds; two staff users call, serve and complete
  tickets the whole time so real-time events keep flowing.
- `dawri_load/ws_latency.py`: opens one ticket WebSocket per customer, calls the next customer
  20 times and measures how long each update takes to reach every open socket.

`docker-compose.loadtest.yml` raises the join rate limit, because every virtual user comes from
the same IP address. Nothing else in the stack changes.

## Run (needs Docker)

```powershell
$env:COMPOSE_FILE = "docker-compose.yml;load-tests/docker-compose.loadtest.yml"
docker compose up --build -d --wait
docker compose exec backend python -m scripts.seed
cd load-tests
uv sync
uv run locust -f locustfile.py --headless --host http://localhost:8080 -u 500 -r 100 -t 2m --reset-stats --csv ../results/locust-500
uv run python -m dawri_load.ws_latency --connections 1000 --json ../results/ws-1000.json
uv run python -m dawri_load.summary ../results
```

On Windows `COMPOSE_FILE` separates files with `;`, on Linux with `:`.

The numbers in [docs/EVALUATION.md](../docs/EVALUATION.md) come from the `Evaluation` workflow
(`.github/workflows/evaluation.yml`), which runs these steps on a fresh database for every level.

## Checks

```powershell
uv run ruff check .
uv run mypy
uv run pytest
```
