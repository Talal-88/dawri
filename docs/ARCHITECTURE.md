# Architecture

This document describes how Dawri is built and why. Individual decisions are recorded in [docs/adr](adr).

## 1. Overview

```mermaid
flowchart LR
  subgraph Clients
    C[Customer phone]
    S[Staff dashboard]
    D[Display TV]
    A[Admin panel]
  end
  C & S & D & A -->|HTTPS REST + WebSocket| N[Nginx: React build and reverse proxy]
  N --> B1[FastAPI worker 1]
  N --> B2[FastAPI worker N]
  B1 & B2 -->|SQLAlchemy async| P[(PostgreSQL 16)]
  B1 & B2 <-->|pub/sub, rate limiting| R[(Redis 7)]
  SIM[Simulator and Locust] --> N
```

- **Nginx** serves the compiled React app and forwards `/api` and `/ws` to the backend.
- **FastAPI** workers are stateless. Any worker can handle any request.
- **PostgreSQL** is the single source of truth for branches, services, tickets and the audit log.
- **Redis** carries real-time events between workers (pub/sub) and stores rate-limit counters.

## 2. Backend layers

```mermaid
flowchart TB
  R[api: route handlers] --> S[services: business rules]
  S --> Repo[repositories: database queries]
  Repo --> M[db: SQLAlchemy models]
  R -.validates with.-> SC[schemas: Pydantic models]
  S --> E[events: Redis publisher]
```

| Layer | Folder | Responsibility |
|---|---|---|
| API | `backend/app/api` | HTTP and WebSocket routes, request parsing, auth dependencies. No business rules. |
| Schemas | `backend/app/schemas` | Pydantic v2 request and response models, used for validation and OpenAPI docs. |
| Services | `backend/app/services` | Queue engine, ETA, analytics, authentication. All business rules live here. |
| Repositories | `backend/app/repositories` | SQLAlchemy queries, including row locking. |
| DB | `backend/app/db` | Engine, session, declarative base and models. |
| Core | `backend/app/core` | Settings, security helpers, logging, error handling. |

Route handlers call one service function and return its result. This keeps the rules testable without HTTP.

## 3. Data model

```mermaid
erDiagram
  BRANCH ||--o{ SERVICE : offers
  BRANCH ||--o{ COUNTER : has
  BRANCH ||--o{ USER : employs
  BRANCH ||--o{ TICKET : issues
  COUNTER }o--o{ SERVICE : handles
  SERVICE ||--o{ TICKET : queues
  SERVICE ||--o{ DAILY_COUNTER : numbers
  COUNTER ||--o{ TICKET : serves
  USER ||--o{ STAFF_SESSION : opens
  COUNTER ||--o{ STAFF_SESSION : at
  USER ||--o{ AUDIT_LOG : writes
  TICKET ||--o{ AUDIT_LOG : about
```

| Table | Key fields |
|---|---|
| branches | id, name, slug (unique), timezone, status (open, paused, closed), no_show_hold_min, created_at |
| services | id, branch_id, name_en, name_ar, prefix (unique per branch), opens_at, closes_at, is_active, default_service_min |
| counters | id, branch_id, name, is_active |
| counter_services | counter_id, service_id (composite primary key) |
| users | id, email (unique), password_hash, full_name, role (staff, admin), branch_id, is_active |
| staff_sessions | id, user_id, counter_id, started_at, ended_at |
| tickets | id, branch_id, service_id, number, code, service_day, status, device_token_hash, priority_at, more_time_used, recall_count, counter_id, called_by, transferred_from_id, created_at, called_at, served_at, finished_at |
| daily_counters | service_id, day, last_number |
| audit_logs | id, actor_user_id, action, ticket_id, payload (jsonb), created_at |

Constraints:

- `tickets (service_id, service_day, number)` is unique, so a ticket number can never repeat on the same day.
- A partial unique index allows only one active ticket per device per branch.

### Ticket life cycle

```mermaid
stateDiagram-v2
  [*] --> waiting: join
  waiting --> called: call next
  waiting --> left: customer leaves
  waiting --> transferred: transfer
  called --> called: recall
  called --> serving: serve
  called --> no_show: no-show
  no_show --> called: recall within hold time
  no_show --> expired: hold time passed
  serving --> served: complete
  serving --> transferred: transfer
  served --> [*]
  left --> [*]
  expired --> [*]
  transferred --> [*]
```

A transfer closes the old ticket and creates a new `waiting` ticket in the target service. The new ticket keeps the original `priority_at`, so the customer does not go to the back of the line.

## 4. Concurrency

Several staff members can press "call next" at the same moment. The queue engine does it in one transaction:

```sql
SELECT id FROM tickets
WHERE status = 'waiting' AND service_id = ANY(:services) AND service_day = :today
ORDER BY priority_at, id
FOR UPDATE SKIP LOCKED
LIMIT 1;
```

`FOR UPDATE` locks the chosen row. `SKIP LOCKED` makes a second transaction pass over that row and take the next one instead of waiting. Each caller gets a different ticket, and no waiting ticket is skipped. Daily numbers come from `daily_counters`, incremented with `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`, which locks the counter row. See [ADR 0001](adr/0001-row-locking-for-call-next.md).

## 5. Real time

Each backend worker keeps its own WebSocket connections in memory (`app/realtime/manager.py`). Two workers behind a load balancer each hold only some of the sockets, so events go through Redis (see [ADR 0002](adr/0002-redis-pubsub-for-websocket-fanout.md)):

```mermaid
sequenceDiagram
  participant Staff
  participant W1 as Worker 1
  participant PG as PostgreSQL
  participant R as Redis
  participant W2 as Worker 2
  participant Phone as Customer phone
  Staff->>W1: POST /staff/call-next
  W1->>PG: lock next ticket, update, COMMIT
  W1->>R: PUBLISH branch:1 {reason, service_ids, called}
  R-->>W1: event
  R-->>W2: event
  W2->>PG: batched ticket views for its connected customers
  W2-->>Phone: ticket.updated / ticket.near / ticket.called
```

- **Publish after commit.** An event is published only once the change is committed, so a client that reloads after an event always sees the new state. Publishing never raises: if Redis is down the request still succeeds and clients catch up on their next resync.
- **Small events.** The event says which branch and services changed, not who should get what. Each worker works out what its own sockets need.
- **Batched views.** For one event a worker builds the views of all its connected customers with a fixed number of queries (positions come from one `row_number()` window query), not several queries per customer.
- **One subscriber per worker.** It uses `PSUBSCRIBE branch:*`, started in the FastAPI lifespan, and reconnects with backoff if Redis drops.
- **Heartbeat.** The server pings every 25 seconds and closes sockets that stay silent for 60 seconds, which clears dead mobile connections.
- **Client.** `frontend/src/realtime/socket.ts` reconnects with exponential backoff and jitter (1 s up to 30 s), answers pings and sends `resync` after every reconnect, because events sent while it was offline are lost.

## 6. Customers without accounts

When a customer joins, the server creates a random ticket token and returns it once. The browser stores it in `localStorage`. The database keeps only a SHA-256 hash of it. The token proves ownership of the ticket for reading, leaving and asking for more time. See [ADR 0003](adr/0003-anonymous-ticket-tokens.md).


On the device the frontend keeps `{ticketId, token, branchSlug}` in `localStorage` (one entry per branch, dropped after a day), so a refresh or a new tab keeps the ticket. When joining it sends the previous token, so the backend recognises the device and enforces one active ticket per branch. A transferred ticket keeps the same token, so the new ticket opens on the same phone.

Customer alerts follow browser rules: sound plays only after the customer taps "Turn on sound alerts" (autoplay policy), the chime is generated with the Web Audio API so no audio files are shipped, vibration uses `navigator.vibrate` where available, and the tab title changes when the ticket is called. Each alert fires once per tab session, even though the server sends "near" again to every new connection.
## 7. Security

- Staff and admin passwords are hashed with Argon2id.
- JWT access tokens carry the user id and role. Role checks are FastAPI dependencies.
- The join endpoint is rate limited per IP address with Redis.
- Every staff action writes an audit log row in the same transaction as the change.
- Secrets come only from environment variables. `.env` is never committed.
