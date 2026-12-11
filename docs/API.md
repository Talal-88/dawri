# API reference

The live, always up-to-date reference is the OpenAPI page served by the backend at `http://localhost:8000/docs`. This file gives the overview.

All REST endpoints are under `/api/v1`.

## Error format

Every error uses the same body:

```json
{
  "error": {
    "code": "ticket_not_found",
    "message": "Ticket 42 does not exist.",
    "details": null
  }
}
```

| Status | Meaning |
|---|---|
| 400 | The request is valid but breaks a business rule |
| 401 | Missing or invalid credentials or ticket token |
| 403 | Authenticated but not allowed (wrong role or branch) |
| 404 | Resource not found |
| 409 | Conflict with the current state (for example the ticket is not waiting) |
| 422 | Request body or parameters failed validation |
| 429 | Too many requests |

## REST endpoints

### System

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness: the process is running |
| GET | `/health/ready` | Readiness: PostgreSQL and Redis are reachable |

### Authentication

| Method | Path | Description |
|---|---|---|
| POST | `/auth/login` | Email and password, returns a JWT access token |
| GET | `/auth/me` | The current user |

### Customer (no account, ticket token in the `X-Ticket-Token` header)

| Method | Path | Description |
|---|---|---|
| GET | `/branches/{slug}` | Branch details and status |
| GET | `/branches/{slug}/services` | Services that accept tickets now |
| POST | `/branches/{slug}/tickets` | Join a queue, returns the ticket and its token |
| GET | `/tickets/{id}` | Ticket status, position and estimated wait |
| POST | `/tickets/{id}/more-time` | Move back a few positions, once per ticket |
| DELETE | `/tickets/{id}` | Leave the queue |
| POST | `/tickets/{id}/push-subscription` | Register a Web Push subscription |

### Display board

| Method | Path | Description |
|---|---|---|
| GET | `/branches/{slug}/display` | Recently called tickets and their counters |

### Staff (JWT, role staff or admin)

| Method | Path | Description |
|---|---|---|
| POST | `/staff/sessions` | Start working at a counter |
| DELETE | `/staff/sessions/current` | Stop working at the counter |
| GET | `/staff/queue` | Waiting tickets for the counter's services |
| POST | `/staff/call-next` | Call the next ticket |
| POST | `/staff/tickets/{id}/recall` | Call the same ticket again |
| POST | `/staff/tickets/{id}/serve` | Customer arrived, start serving |
| POST | `/staff/tickets/{id}/complete` | Service finished |
| POST | `/staff/tickets/{id}/no-show` | Customer did not come |
| POST | `/staff/tickets/{id}/transfer` | Move the ticket to another service |

### Admin (JWT, role admin)

| Method | Path | Description |
|---|---|---|
| GET, POST | `/admin/branches` | List and create branches |
| GET, PATCH, DELETE | `/admin/branches/{id}` | Read, update, delete a branch |
| POST | `/admin/branches/{id}/status` | Open, pause or close the queue |
| GET | `/admin/branches/{id}/qr.png` | QR code for the join page |
| GET, POST, PATCH, DELETE | `/admin/services`, `/admin/counters`, `/admin/users` | Manage services, counters and staff |
| GET | `/admin/audit-logs` | Staff action history |
| GET | `/admin/analytics/summary` | Waiting and service time statistics |
| GET | `/admin/analytics/heatmap` | Tickets by weekday and hour |
| GET | `/admin/analytics/staff` | Performance per staff member |
| GET | `/admin/reports/daily.csv` | Daily report as CSV |

## WebSocket endpoints

| Path | Who | Authentication |
|---|---|---|
| `/ws/tickets/{id}?token=...` | Customer | Ticket token |
| `/ws/staff?token=...` | Staff | JWT |
| `/ws/display/{slug}` | Display board | None (public data only) |

Every message is JSON with a `type` and a `data` field.

### Server to client

| Type | Sent to | Data |
|---|---|---|
| `ticket.updated` | Customer | status, position, eta_minutes, now_serving |
| `ticket.near` | Customer | position (sent once at 3 positions away) |
| `ticket.called` | Customer | counter name |
| `queue.changed` | Staff | waiting list for the counter's services |
| `display.called` | Display | ticket code, counter name |
| `branch.status` | All | open, paused or closed |
| `ping` | All | Heartbeat every 25 seconds |

### Client to server

| Type | Meaning |
|---|---|
| `pong` | Answer to `ping` |
| `resync` | Ask for a full snapshot after reconnecting |
