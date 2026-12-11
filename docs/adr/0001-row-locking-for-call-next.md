# 0001. Row locking for call next

Date: 2026-12-11
Status: Accepted

## Context

Several staff members can press "call next" at the same time for the same service. Without protection, two transactions can read the same oldest waiting ticket and both mark it as called. One customer is then called to two counters and another customer is never called in order.

## Options

1. A single Redis lock around "call next". Simple, but it serialises every counter in the branch and adds a second system to the transaction.
2. `SELECT ... FOR UPDATE` on the oldest ticket. Correct, but the second transaction waits for the first and then finds that the ticket is no longer waiting, so it must retry.
3. `SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1`. The second transaction skips the locked row and takes the next waiting ticket immediately.

## Decision

Use option 3 inside one database transaction: select the next waiting ticket with `FOR UPDATE SKIP LOCKED`, update it to `called`, write the audit log row, commit.

Daily ticket numbers use a `daily_counters` row per service and day, incremented with `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`. The unique constraint on `(service_id, service_day, number)` is a second line of defence.

## Consequences

- Each concurrent caller gets a different ticket, with no waiting and no retries.
- The rule depends on PostgreSQL. Tests must run against PostgreSQL, not SQLite.
- An automated test calls "next" from 20 concurrent sessions over 1,000 tickets and checks for zero duplicates and zero skipped tickets.
