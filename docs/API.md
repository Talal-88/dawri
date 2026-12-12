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
| GET | `/push/config` | Whether Web Push is on, and the VAPID public key |
| PUT | `/tickets/{id}/push` | Get this ticket's alerts as push notifications (`PushSubscription.toJSON()` plus `lang`) |
| DELETE | `/tickets/{id}/push` | Stop push notifications for this ticket |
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
| Estimated wait | People ahead x minutes per customer / open counters. Minutes per customer blend the last 20 real service times of the service (14 days, each capped at 60 minutes) with the admin's default, which counts as 5 customers |
| Push alerts | "Almost your turn" once when the ticket reaches position 3, and "your turn" on every call. Endpoints must be https on a known push service (`PUSH_ALLOWED_HOSTS`); gone subscriptions (404, 410) are deleted |
| Audit | Every staff action and customer leave or more-time writes an `audit_logs` row |

### Admin (JWT, role admin)

| Method | Path | Description |
|---|---|---|
| GET, POST | `/admin/branches` | List and create branches (a new branch starts `closed`) |
| PATCH | `/admin/branches/{id}` | Change name, link name (slug), time zone or no-show hold |
| POST | `/admin/branches/{id}/status` | Open, pause or close the queue (`{"status": "paused"}`); screens are told at once |
| GET | `/admin/branches/{id}/qr.png`, `/admin/branches/{id}/qr.svg` | QR code of the join link `PUBLIC_APP_URL/b/{slug}` (`?scale=2..40`) |
| GET, POST | `/admin/branches/{id}/services` | List and add services |
| PATCH | `/admin/services/{id}` | Change a service, its hours, or deactivate it |
| GET, POST | `/admin/branches/{id}/counters` | List and add counters with the services they serve |
| PATCH | `/admin/counters/{id}` | Rename, change services, or deactivate a counter |
| GET, POST | `/admin/users` | List accounts (`?branch_id=`) and create staff or admin accounts |
| PATCH | `/admin/users/{id}` | Change name, role, branch, reset the password, or deactivate |
| GET | `/admin/audit-logs` | Audit log, newest first (`?branch_id=&action=&limit=`, next page with `before_id=next_before_id`) |

| Method | Path | Description |
|---|---|---|
| GET | `/admin/analytics/summary` | Totals, average and 90th percentile wait, average service time, per service and per day (`?branch_id=&from=&to=`) |
| GET | `/admin/analytics/heatmap` | Tickets by ISO weekday and hour in the branch's time zone |
| GET | `/admin/analytics/staff` | Called, served, no-shows and average service time per staff member |
| GET | `/admin/reports/daily.csv` | One row per ticket of a day (`?branch_id=&day=`), UTF-8 with BOM for Excel, formula-like cells escaped |

Analytics ranges are service days in the branch's time zone, `from` and `to` inclusive, at most 366 days (`400 invalid_range`); without them the last 7 days. Waiting time is joining to being called; service time is serve to complete.

Nothing is deleted: services, counters and accounts are deactivated, so old tickets and audit rows keep their links. Admin conflicts return `409` with these codes:

| Code | When |
|---|---|
| `slug_taken`, `prefix_taken`, `counter_name_taken`, `email_taken` | The name, letter or email is already used |
| `service_not_in_branch` | A counter gets a service of another branch |
| `counter_in_use` | Deactivating a counter someone works at |
| `invalid_hours` | A service would close before it opens |
| `branch_required` | A staff account without a branch |
| `cannot_change_self` | An admin deactivating or demoting their own account |

Deactivating an account or moving it to another branch ends its counter session, and its token stops working.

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
