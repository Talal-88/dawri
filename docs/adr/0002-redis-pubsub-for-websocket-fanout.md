# 0002. Redis pub/sub for WebSocket fan-out

Date: 2026-12-11
Status: Accepted

## Context

The backend runs several workers so it can use more than one CPU core and survive a worker restart. A WebSocket connection lives inside one worker. When staff on worker 1 call a ticket, the customer may be connected to worker 2.

## Decision

The service layer publishes every queue event to the Redis channel `branch:{branch_id}` after the database transaction commits. Each worker runs one subscriber task, keeps a map of local connections by branch and ticket, and forwards each event to the right local sockets.

## Consequences

- Workers stay stateless and can be added or removed freely.
- Redis becomes required for real-time updates. If it is down, the REST API still works and clients fall back to polling the REST snapshot.
- Pub/sub does not store messages. A client that was disconnected asks for a fresh snapshot (`resync`) after reconnecting, so missed events do not matter.
