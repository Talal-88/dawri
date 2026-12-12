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
| POST | `/branches/{slug}/tickets` | Join a queue, returns the ticket and its token. Send the previous `X-Ticket-Token` (if any) so the device keeps its identity. Rate limited per IP (429 with `Retry-After`) |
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
| GET | `/staff/branch` | The branch's services and counters, with who works at each counter (admins pass `?branch_id=`) |
| POST | `/staff/sessions` | Start working at a counter |
| GET | `/staff/sessions/current` | The counter the staff member works at |
| DELETE | `/staff/sessions/current` | Stop working at the counter |
| GET | `/staff/queue` | Current ticket, waiting tickets for the counter's services, and missed customers (no-shows of this counter still inside the hold time, with `no_show_hold_min`) |
| POST | `/staff/call-next` | Call the next ticket (completes a ticket still being served; refuses while a called ticket is not served yet) |
| POST | `/staff/tickets/{id}/recall` | Call the same ticket again |
| POST | `/staff/tickets/{id}/serve` | Customer arrived, start serving |
| POST | `/staff/tickets/{id}/complete` | Service finished |
| POST | `/staff/tickets/{id}/no-show` | Customer did not come |
| POST | `/staff/tickets/{id}/transfer` | Move the ticket to another service, keeping its place in line (returns the new ticket) |

Staff ticket endpoints need an open counter session (`409 no_active_session` otherwise). An action that does not fit the ticket's status returns `409 invalid_ticket_status`.

### Ticket rules

| Rule | Behaviour |
|---|---|
| Numbering | `A-001`, `A-002`, ... per service, restarting each day in the branch's time zone |
| Order | By `priority_at` (join time), then id |
| More time | Once per waiting ticket: moves it behind the next 3 waiting tickets |
| No-show | Held for the branch's `no_show_hold_min`; can be recalled during the hold, then expires |
| Transfer | Old ticket becomes `transferred`, a new waiting ticket keeps the original `priority_at` |
| One per device | A device (token) holds at most one active ticket per branch (`409 active_ticket_exists`) |
| Audit | Every staff action and customer leave or more-time writes an `audit_logs` row |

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

Every message is JSON with a `type` and a `data` field. On connect the server sends a snapshot (`ticket.updated`, `queue.changed` or `display.snapshot`), then live events.

### Server to client

| Type | Sent to | Data |
|---|---|---|
| `ticket.updated` | Customer | The same ticket object as `GET /tickets/{id}`: status, position, people_ahead, estimated_wait_min, now_serving, counter_name ... |
| `ticket.near` | Customer | `position`, sent once when the ticket is 3 or fewer places from the front |
| `ticket.called` | Customer | `counter_name` |
| `queue.changed` | Staff | `service_ids` and `reason`; the staff screen reloads `GET /staff/queue` |
| `display.snapshot` | Display | `branch_name` and the tickets being called or served now |
| `display.called` | Display | `code`, `counter_name` |
| `ping` | All | `null`, heartbeat every 25 seconds |

### Client to server

| Type | Meaning |
|---|---|
| `pong` | Answer to `ping`. A socket that sends nothing for 60 seconds is closed |
| `resync` | Ask for a full snapshot again (sent after every reconnect) |

### Close codes

| Code | Meaning | Client should reconnect |
|---|---|---|
| 4401 | Missing or wrong token | No |
| 4403 | Not allowed (for example a customer account on the staff socket) | No |
| 4404 | Unknown ticket or branch | No |
| 4408 | No answer to the heartbeat | Yes |
