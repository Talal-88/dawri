# Evaluation

Every number on this page comes from a script or test in this repository and can be measured
again with the commands below. Nothing is estimated.

- **Date:** 12 December 2026
- **Version:** Dawri 0.8.0 plus the evaluation tools (pull request #65)
- **Where:** the [Evaluation workflow](../.github/workflows/evaluation.yml), run
  [48963311517](https://github.com/Talal-88/dawri/actions/runs/48963311517), on GitHub-hosted
  `ubuntu-latest` runners. Each job runs on its own runner and records its hardware:

| Job | CPU | Memory |
|---|---|---|
| Concurrency, coverage, simulator | 4 vCPU Intel Xeon 6975P-C | 15 GiB |
| Load test and real-time latency | 4 vCPU AMD EPYC 9V45 | 15 GiB |
| Lighthouse | 4 vCPU Intel Xeon 6975P-C, Chrome 158 | 15 GiB |

The stack, the load generator and the browser share one machine. Locust and the latency probe
compete with the server for the same 4 vCPUs, so these are conservative numbers for a small
single-machine deployment, not for a tuned production cluster.

## Summary

| # | What | Target | Result |
|---|---|---|---|
| 1 | Concurrency correctness | 0 duplicate, 0 skipped | **0 duplicates and 0 skipped** in 10 of 10 runs (20 staff, 1,000 tickets each) |
| 2 | API performance | Report RPS and p50/p95 at 100, 500, 1,000 users | **52.7 / 222.6 / 49.9 RPS**; p50 8 / 230 / 25,000 ms; p95 39 / 880 / 30,000 ms. Saturates between 750 and 1,000 users (see below) |
| 3 | Real-time latency | Report p95 and concurrent connections | **p95 118 ms at 1,000 sockets**, 433 ms at 2,000; 1,999 sockets received every update (0 missed) |
| 4 | ETA accuracy | MAE of both models and % improvement | **11.5% lower error** (2.42 to 2.14 min) when the admin's defaults are wrong; 15.8% when a service slows down; -1.8% when the defaults were already right |
| 5 | Test coverage | At least 80% backend | **Backend 90.9%** of lines (63.4% of branches); frontend 94.6% of lines |
| 6 | Frontend quality | Lighthouse Performance and Accessibility (mobile) | **Performance 100, Accessibility 100** (median of 5 runs) |
| 7 | Real pilot | Optional | Not done |

## 1. Concurrency correctness

**Method.** [`backend/tests/test_concurrency.py`](../backend/tests/test_concurrency.py) creates
a branch with 1,000 waiting tickets and 20 staff members at 20 counters. All 20 start at the same
moment, each with its own database connection, and call next, serve, repeat until nobody is
waiting. "Call next" picks the ticket with `SELECT ... FOR UPDATE SKIP LOCKED`. The test
asserts that every ticket was called exactly once. The workflow runs it 10 times on
PostgreSQL 16.

| Runs | Tickets per run | Duplicates | Skipped | Time per run | Calls per second |
|---|---|---|---|---|---|
| 10 | 1,000 | 0 in every run | 0 in every run | 4.68 to 4.92 s | 203 to 214 |

Each staff member called exactly 50 tickets in every run, so the work was also spread evenly.

## 2. API performance (Locust)

**Method.** [`load-tests/locustfile.py`](../load-tests/locustfile.py) against the Docker Compose
stack through nginx, as a real phone would reach it: 2 Uvicorn workers, PostgreSQL 16, Redis 7.
Each level starts on a fresh database, ramps up at 100 users per second and runs for 2 minutes;
statistics are reset once all users are running.

- A customer joins the queue once, then every 1 to 3 seconds looks at its ticket (6 of 9
  requests), the service list (2 of 9) or the display data (1 of 9).
- Two staff users call, serve and complete tickets the whole time, so real-time events keep
  flowing.
- Only change to the stack: the join rate limit is raised
  ([`docker-compose.loadtest.yml`](../load-tests/docker-compose.loadtest.yml)), because every
  virtual user comes from the same IP address.

| Users | Requests | Requests/s | p50 (ms) | p95 (ms) | p99 (ms) | Failures | CPU, app workers | CPU, PostgreSQL |
|---|---|---|---|---|---|---|---|---|
| 100 | 6,298 | 52.7 | 8 | 39 | 1,100 | 0 | 33% | 6% |
| 500 | 25,819 | 222.6 | 230 | 880 | 2,500 | 0 | 188% | 82% |
| 750 | 32,522 | 287.9 | 560 | 1,700 | 3,900 | 0 | 201% | 65% |
| 1,000 | 5,507 | 49.9 | 25,000 | 30,000 | 59,000 | 1,212 (22%) | saturated, then idle while waiting | |

CPU is the median of `docker stats` samples taken every 5 seconds; 100% is one core.

**What limits it.** The two Uvicorn workers are single-threaded Python processes. From 500 users
on they use about 200% CPU, which means both are fully busy, while PostgreSQL, nginx and Redis still
have room. 750 users is the highest level that ran without errors, at about 288 requests per
second. At 1,000 users requests arrive faster (about 500 per second offered) than the two
workers can answer them. Requests waiting for the CPU keep holding a database connection, the
pool of 30 connections per worker runs out, and new requests wait 30 seconds, then fail with
`QueuePool limit of size 10 overflow 20 reached, connection timed out` (recorded in the
server log). Throughput then collapses instead of levelling off.

**Variation between machines.** The first run of the same workflow
([48962046470](https://github.com/Talal-88/dawri/actions/runs/48962046470)) got an Intel
Xeon 6975P-C load runner: 500 users gave 249.8 requests/s with p50 18 ms and p95 170 ms, and
1,000 users failed the same way. Absolute latencies depend on the runner; the saturation point
did not change.

**What would raise the limit** (not done yet, so not measured):

- More app workers or more machines. Real-time events already go through Redis pub/sub, so
  extra workers need no code change.
- Cache the service list and the display data for a second or two: they are the same for
  every customer in a branch.
- Fail fast under overload (a short pool timeout and a `503`) instead of letting requests wait
  30 seconds.

## 3. Real-time latency (WebSockets)

**Method.** [`load-tests/dawri_load/ws_latency.py`](../load-tests/dawri_load/ws_latency.py) on a
fresh stack per level. N customers join and each opens its ticket WebSocket through nginx, as
the ticket page does. A staff member then calls the next customer 20 times. For each call, the
time from sending the "call next" request to each socket's first `ticket.updated` message is
one sample, so N x 20 samples per level. The clock is one process's `perf_counter`, so
client and timer share a clock. A sample includes the HTTP request, the database commit, Redis
pub/sub to both workers, building every customer's view and the hop through nginx. All
sockets live in one Python process on the same machine, so at high counts part of the time is
the probe itself reading 2,000 messages.

| Open sockets | Received every update | Samples | Missed | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
|---|---|---|---|---|---|---|---|
| 250 | 250 | 5,000 | 0 | 33.3 | 43.4 | 48.4 | 50.8 |
| 500 | 500 | 10,000 | 0 | 47.7 | 65.9 | 181.6 | 190.3 |
| 1,000 | 1,000 | 20,000 | 0 | 74.8 | 117.8 | 257.1 | 273.6 |
| 2,000 | 1,999 | 39,980 | 0 | 131.1 | 433.0 | 463.2 | 481.0 |

At 2,000, one of the 2,000 sockets did not open; every open socket received all 20 updates.
Latency grows with the number of sockets because each call sends one message to every
customer of the branch. The view of all of them is built with a fixed number of queries per
worker, so the database cost does not grow per customer.

## 4. ETA accuracy (simulator)

**Method.** [`simulator/`](../simulator) generates 30 days at a branch with the demo services:

- Customers arrive as a Poisson process whose rate changes every hour (morning rush, quiet
  lunch, afternoon peak).
- Service times are log-normal with a coefficient of variation of 0.6.
- 5% of customers do not show up.
- Each service has its own counters and a first-come, first-served line.

When a customer joins, both models predict the wait with Dawri's formula, people ahead x
minutes per customer / open counters:

- **Naive:** the fixed minutes per customer the admin typed in (Dawri up to v0.7.0).
- **Smart:** those minutes blended with the latest 20 real service times (Dawri v0.8.0). The
  code is imported from [`backend/app/services/eta.py`](../backend/app/services/eta.py), so it is
  exactly what ships.

The error is the predicted minus the actual time from joining to being called. Seed 2026, plus
10 repeat runs with other seeds for the range. The runner gave the same numbers as a Windows
laptop, which shows the simulator is deterministic.

| Scenario | Customers | Mean wait | MAE naive | MAE smart | Improvement | Range over 10 seeds |
|---|---|---|---|---|---|---|
| Admin defaults wrong (A 5 vs 7, B 8 vs 6, C 12 vs 15 min) | 5,258 | 4.9 min | 2.42 min | 2.14 min | **11.5%** | 6.2% to 12.6% |
| Service A slows from 6 to 9 min on day 10 | 5,063 | 6.6 min | 3.03 min | 2.55 min | **15.8%** | 7.8% to 15.8% |
| Control: every default exactly right | 5,258 | 4.9 min | 2.10 min | 2.14 min | -1.8% | -2.5% to 1.2% |

Per service, the largest gain is on the service that slowed down (A in the drift scenario,
29.4%). In the control the smart model is slightly worse, because 20 noisy samples are a little
less accurate than a default that is already perfect. This is the expected price of learning.

**Weakness found.** Both models promise too short a wait: the mean error (bias) is -1.53 min
for the naive and -1.36 min for the smart model in the first scenario. The formula counts only
the people waiting and ignores the time left for customers already at a counter. Adding the
expected remaining service time is the next improvement.

## 5. Test coverage

**Method.** `pytest --cov` (branch coverage on) with PostgreSQL and Redis, and
`vitest run --coverage` (V8), in the workflow's first job.

| Part | Lines | Branches | Other |
|---|---|---|---|
| Backend (`app/`) | **90.9%** (2,167 of 2,385) | 63.4% (203 of 320) | |
| Frontend (`src/`) | **94.6%** | 83.3% | Statements 91.7%, functions 89.1% |

The simulator (20 tests) and the load tools (10 tests) have their own tests, run on every pull
request, and are not counted above.

## 6. Frontend quality (Lighthouse)

**Method.** [`frontend/scripts/lighthouse-ticket.mjs`](../frontend/scripts/lighthouse-ticket.mjs)
joins the queue on the production build served by nginx and stores the ticket's token in the
page's localStorage, as the join page does. It then runs Lighthouse 13.8 on the ticket page
`/t/{id}` with Lighthouse's default mobile settings (a mid-range phone on a slow 4G connection,
simulated, with a 4x slower CPU). It reports the median of 5 runs. The audited page is the
live ticket view with its WebSocket open.

| Performance | Accessibility | Best practices | SEO | LCP | FCP | TBT | CLS |
|---|---|---|---|---|---|---|---|
| **100** | **100** | 96 | 91 | 767 ms | 609 ms | 63 ms | 0.042 |

Performance was 100, 100, 99, 100 and 99 in the five runs. The full HTML reports are in the run's
`evaluation-lighthouse` artifact.

## 7. Real pilot

Not done. The system has not been used with real customers yet.

## How to measure again

All results: open the Actions tab, choose **Evaluation**, then **Run workflow**, or:

```powershell
gh workflow run evaluation.yml
```

The run summary shows the tables, and the artifacts `evaluation-correctness`,
`evaluation-load` and `evaluation-lighthouse` hold the raw files (Locust CSV and HTML, probe JSON,
`docker stats` samples, coverage JSON, Lighthouse reports, hardware).

Single parts on your own machine (PowerShell):

```powershell
# ETA accuracy (no database needed)
cd simulator; uv sync; uv run python -m dawri_sim

# Concurrency proof and backend coverage (needs PostgreSQL and Redis)
cd backend; uv run pytest tests/test_concurrency.py -s; uv run pytest --cov

# Frontend coverage
cd frontend; npm run test:coverage

# Load test, latency and Lighthouse: start the stack with the load-test settings first
$env:COMPOSE_FILE = "docker-compose.yml;load-tests/docker-compose.loadtest.yml"
docker compose up --build -d --wait
docker compose exec backend python -m scripts.seed
cd load-tests; uv sync
uv run locust -f locustfile.py --headless --host http://localhost:8080 -u 500 -r 100 -t 2m --reset-stats --csv ../results/locust-500
uv run python -m dawri_load.ws_latency --connections 1000 --json ../results/ws-1000.json
cd ../frontend; node scripts/lighthouse-ticket.mjs --base http://localhost:8080 --runs 5 --out ../results
```

Numbers measured on other hardware will differ; the method stays the same.
